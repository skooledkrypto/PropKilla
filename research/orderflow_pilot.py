"""Runs the order-flow pipeline on the pilot sample (Round 3, Track B) and writes
research/runs/2026-12-06-round3/orderflow_pilot.json: data checks, feature summary and SIGNAL FREQUENCY only.

    uv run python -m research.orderflow_pilot

NO strategy conclusion is drawn here: no trade is simulated and no forward price is read. The sample (3 months of
one market) is far too small for that; it exists to prove the pipeline and to size a real order-flow round.
The pilot window (2025-08-01 to 2025-10-31) is inside the research period; the holdout starts 2025-12-02 and the
bars are cut before it.
"""
from __future__ import annotations

import json
import sys
from datetime import date

import numpy as np
import pandas as pd

from config.loader import load_instruments, resolve
from data import calendar as cal
from data import store
from data.orderflow_loader import load_ticks
from research import orderflow as of
from research.backtest.bars import Bars

SYMBOL, SCHEMA = "M2K", "tbbo"
WARMUP_START, START, END = "2025-06-02", "2025-08-01", "2025-11-01"      # bars from June so the 20-session ADR exists in August
OUT = "research/runs/2026-12-06-round3/orderflow_pilot.json"


def main() -> int:
    inst = load_instruments()[SYMBOL]
    ticks = load_ticks(SYMBOL, SCHEMA)
    bars_df = store.load_bars("databento", SYMBOL, start=WARMUP_START, end=END)[["open", "high", "low", "close", "volume"]]
    assert bars_df.index.max() < pd.Timestamp("2025-12-02", tz="UTC"), "the pilot must stay out of the holdout"
    feat = of.minute_features(ticks, inst)
    joined = of.join_bars(bars_df, feat, inst)
    in_win = joined.index >= pd.Timestamp(START, tz="UTC")
    j = joined[in_win]
    bars = Bars.from_df(bars_df, inst)
    days_all = np.unique(bars.day[np.asarray(in_win)])
    from research import compose as cp
    ctx = cp.get_ctx(bars)
    rth = ctx.rth & np.asarray(in_win)
    rth_days = np.unique(bars.day[rth])
    # the large-trade threshold needs 5 earlier tick days, so frequency is measured from the 6th tick day on
    tick_days = np.unique(cal.trading_day_ordinals(feat.index))
    freq_days = rth_days[rth_days >= tick_days[5]]
    sig = of.draft_signals(bars, joined)
    freq = of.signal_frequency(bars, sig, freq_days)
    known = of.known_time(ticks)
    lag = (known - pd.DatetimeIndex(ticks["ts_event"]).as_unit("ns")).total_seconds()
    jr = joined[rth]
    q = lambda s, p: float(np.nanquantile(s.to_numpy(dtype=float), p))
    orders = of.aggregate_orders(ticks, known)
    out = {
        "symbol": SYMBOL, "schema": SCHEMA, "contract": f"{SYMBOL}.v.0", "window": [START, END], "ticks": int(len(ticks)),
        "tick_days": int(len(tick_days)), "rth_days": int(len(rth_days)), "frequency_days": int(len(freq_days)),
        "first_frequency_day": str(date.fromordinal(int(freq_days[0]))),
        "side_share": {k: float(v) for k, v in ticks["side"].value_counts(normalize=True).items()},
        "aggressor_orders": int(len(orders)), "prints_per_order": float(len(ticks) / len(orders)),
        "order_size_quantiles": {str(p): float(np.quantile(orders["size"], p)) for p in (0.5, 0.9, 0.99, 0.999)},
        "large_threshold_range": [float(np.nanmin(feat["large_thr"])), float(np.nanmax(feat["large_thr"]))],
        "receive_lag_seconds": {"median": float(np.median(lag)), "p99": float(np.quantile(lag, 0.99)), "max": float(lag.max())},
        "late_prints": int(feat["late_n"].sum()), "late_share": float(feat["late_n"].sum() / len(ticks)),
        "bad_quotes_share": float(1 - feat["quote_n"].sum() / len(ticks)),
        "price_vs_quote_agrees_with_side": float(((ticks["side"] == "B") == (ticks["price"] >= ticks["ask_px_00"]))[ticks["side"].isin(["A", "B"])].mean()),
        "volume_check": of.volume_check(j),
        "rth_minute_summary": {
            "bars": int(len(jr)), "volume_mean": float(jr["of_volume"].mean()), "trades_mean": float(jr["n_trades"].mean()),
            "abs_delta_mean": float(jr["delta"].abs().mean()), "abs_delta_ratio_median": q(jr["delta_ratio"].abs(), 0.5),
            "bars_with_large_trade": float(((jr["large_buy_n"] + jr["large_sell_n"]) > 0).mean()),
            "spread_ticks_mean": float(jr["spread_ticks_mean"].mean()), "top_size_median": q(jr["bid_sz_last"], 0.5),
            "abs_book_imb_mean": float(jr["book_imb_mean"].abs().mean()), "bars_without_ticks": float((jr["n_trades"] == 0).mean())},
        "session_cum_delta_abs_at_close_median": float(jr["cum_delta_rth"].groupby(bars.day[rth]).last().abs().median()),
        "signal_frequency": freq,
        "degraded_days_reported_by_databento": ["2025-09-17", "2025-09-24"],
        "note": "Frequency only. No trade was simulated and no forward price was read. Not a strategy result.",
    }
    resolve(OUT).write_text(json.dumps(out, indent=1), encoding="utf-8")
    joined.to_parquet(store.STORE_DIR / "databento" / SYMBOL / "orderflow-1m-pilot.parquet")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
