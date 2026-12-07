"""Kronos forecasts for the Round 2 `kronos` setup (family 9). Local CPU inference only: no API, no paid service.

    uv run --group kronos python -m research.kronos_forecast --probe            # time 200 forecasts, print the projection
    uv run --group kronos python -m research.kronos_forecast --run screen       # forecasts for the screening days
    uv run --group kronos python -m research.kronos_forecast --run research     # ... and the validation days (finalists only)

At each half hour of the regular session (bars with session minute % 30 == 29) the model gets the previous 240
complete five-minute bars and forecasts the next 6. Stored per checkpoint: the forecast change of the close after
3 and 6 five-minute bars, in ADR units. Only bars that closed at or before the checkpoint are used.
The holdout is never loaded (the data comes from research.funnel.Run, which drops it).

Model code: reference/Kronos (MIT). Weights: HuggingFace NeoQuasar/Kronos-mini and NeoQuasar/Kronos-Tokenizer-2k.
"""
from __future__ import annotations

import argparse
import sys
import time

import numpy as np
import pandas as pd

from config.loader import ROOT
from research import compose as cp
from research.funnel import Run

LOOKBACK, PRED_LEN, BATCH = 240, 6, 48
OUT_DIR = ROOT / "data" / "store" / "kronos"
SYMBOLS = ("MES", "MNQ", "MYM", "M2K")


def load_predictor():
    import torch
    sys.path.insert(0, str(ROOT / "reference" / "Kronos"))
    from model import Kronos, KronosPredictor, KronosTokenizer
    torch.manual_seed(0)
    # The weight files are downloaded once with curl into data/store/kronos_weights/ (huggingface_hub's own
    # downloader crashes on this PC: truststore recursion error). Loaded from disk; no network use here.
    w = ROOT / "data" / "store" / "kronos_weights"
    tok = KronosTokenizer.from_pretrained(str(w / "tok"))
    model = Kronos.from_pretrained(str(w / "mini"))
    tok.eval()
    model.eval()
    return KronosPredictor(model, tok, device="cpu", max_context=2048)


def five_minute(bars) -> pd.DataFrame:
    """Five-minute bars from the 1-minute bars; a bar is labelled by its END time (CT, no timezone)."""
    idx = bars.index.tz_convert("America/Chicago").tz_localize(None)
    df = pd.DataFrame({"open": bars.open, "high": bars.high, "low": bars.low, "close": bars.close, "volume": bars.volume}, index=idx)
    g = df.groupby(df.index.floor("5min"))
    out = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                        "close": g["close"].last(), "volume": g["volume"].sum()})
    out.index = out.index + pd.Timedelta(minutes=5)
    return out


def checkpoints(run: Run, sym: str, which: str) -> tuple[np.ndarray, pd.DataFrame, object]:
    d = run.data(sym)
    bars = d["screen"] if which == "screen" else d["research"]
    ctx = cp.get_ctx(bars)
    at = np.flatnonzero(ctx.rth & (ctx.m % 30 == 29) & (ctx.m < ctx.session_len - 20) & np.isfinite(ctx.adr))
    return at, five_minute(bars), bars


def forecast(pred, bars, f5: pd.DataFrame, at: np.ndarray, sample_count: int, log=None) -> pd.DataFrame:
    import torch
    ctx = cp.get_ctx(bars)
    ends = bars.index[at].tz_convert("America/Chicago").tz_localize(None) + pd.Timedelta(minutes=1)   # checkpoint = close of bar i
    pos = f5.index.searchsorted(ends, side="right")            # five-minute bars that ended at or before the checkpoint
    rows, t0 = [], time.time()
    for b0 in range(0, len(at), BATCH):
        sel = [k for k in range(b0, min(b0 + BATCH, len(at))) if pos[k] >= LOOKBACK]
        if not sel:
            continue
        dfs = [f5.iloc[pos[k] - LOOKBACK:pos[k]].reset_index(drop=True) for k in sel]
        xts = [pd.Series(f5.index[pos[k] - LOOKBACK:pos[k]] - pd.Timedelta(minutes=5)) for k in sel]
        yts = [pd.Series(pd.date_range(ends[k], periods=PRED_LEN, freq="5min")) for k in sel]
        torch.manual_seed(int(at[sel[0]]))                     # repeatable: the seed depends only on the first checkpoint of the batch
        out = pred.predict_batch(dfs, xts, yts, PRED_LEN, T=1.0, top_k=0, top_p=0.9, sample_count=sample_count, verbose=False)
        for k, o in zip(sel, out):
            last, adr = float(dfs[sel.index(k)]["close"].iloc[-1]), float(ctx.adr[at[k]])
            rows.append((bars.index[at[k]], (float(o["close"].iloc[2]) - last) / adr, (float(o["close"].iloc[5]) - last) / adr))
        if log and (b0 // BATCH) % 20 == 0:
            log(f"  {b0 + len(sel)}/{len(at)} checkpoints, {time.time() - t0:.0f}s")
    return pd.DataFrame(rows, columns=["ts", "h3", "h6"]).set_index("ts")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config/round2.yaml")
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--run", choices=["screen", "research"])
    ap.add_argument("--samples", type=int, default=3)
    ap.add_argument("--symbols", nargs="*", default=list(SYMBOLS))
    ap.add_argument("--threads", type=int, default=0)
    args = ap.parse_args(argv)
    if args.threads:
        import torch
        torch.set_num_threads(args.threads)
    run = Run(args.config, log=lambda *_: None)
    pred = load_predictor()
    if args.probe:
        at, f5, bars = checkpoints(run, "MES", "screen")
        n_all = sum(len(checkpoints(run, s, "screen")[0]) for s in SYMBOLS)
        sub = at[2000:2200]
        for sc in (3, 1):
            t0 = time.time()
            out = forecast(pred, bars, f5, sub, sc)
            per = (time.time() - t0) / max(len(out), 1)
            print(f"PROBE samples={sc}: {len(out)} forecasts in {time.time() - t0:.1f}s = {per:.3f}s each; "
                  f"projected {per * n_all / 3600:.2f} hours for {n_all} screening checkpoints", flush=True)
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for sym in args.symbols:
        path = OUT_DIR / f"{sym}_{args.run}.parquet"
        if path.exists():
            print(f"{sym}: {path.name} exists, skipped", flush=True)
            continue
        at, f5, bars = checkpoints(run, sym, args.run)
        out = forecast(pred, bars, f5, at, args.samples, log=lambda m: print(sym, m, flush=True))
        out.to_parquet(path)
        print(f"{sym}: {len(out)} forecasts saved", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
