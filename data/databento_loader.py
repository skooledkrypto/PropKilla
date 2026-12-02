"""Databento historical loader (research data only).

Safety:
  * The API key is read from the environment / gitignored .env (DATABENTO_API_KEY). It is never printed.
  * Every download is preceded by a cost estimate (metadata.get_cost, which is free).
  * Spend limits live in config/data_spend.yaml and are enforced by data/spend.py: a hard ceiling (project
    cap, never more than the credits), an ask-first limit per download, and no buying the same range twice.

CLI:
  uv run python -m data.databento_loader --check-key
  uv run python -m data.databento_loader --symbols MNQ MES --start 2024-01-01 --end 2024-02-01            # estimate only
  uv run python -m data.databento_loader --symbols MNQ MES --start 2024-01-01 --end 2024-02-01 --download
  ... --download --allow-cost-over 25      # only after Connor approved a download of up to $25
"""
from __future__ import annotations

import argparse
import os
import pathlib
import sys
from dataclasses import dataclass

import pandas as pd
from dotenv import load_dotenv

from config.loader import ROOT, load_yaml
from data import rolls, spend, store

DATASET = "GLBX.MDP3"
SCHEMA = "ohlcv-1m"
ENV_KEY = "DATABENTO_API_KEY"


class MissingKeyError(RuntimeError):
    pass


CostCapError = spend.SpendLimitError       # kept as an alias: every refusal comes from the spend guard


@dataclass(frozen=True)
class Estimate:
    symbol: str
    cost_usd: float


def get_client(client=None):
    """Return a Databento Historical client. `client` lets tests inject a mock."""
    if client is not None:
        return client
    load_dotenv(ROOT / ".env")
    key = os.environ.get(ENV_KEY, "").strip()
    if not key:
        raise MissingKeyError(f"{ENV_KEY} is not set. Put it in {ROOT / '.env'} (see .env.example and docs/CONNOR_TODO.md).")
    import databento as db
    return db.Historical(key)


def parent_symbol(root: str) -> str:
    return f"{root}.FUT"


def estimate_cost(symbols: list[str], start: str, end: str, client=None) -> list[Estimate]:
    client = get_client(client)
    out = []
    for s in symbols:
        cost = client.metadata.get_cost(dataset=DATASET, symbols=[parent_symbol(s)], schema=SCHEMA,
                                        stype_in="parent", start=start, end=end)
        out.append(Estimate(s, float(cost)))
    return out


def estimate_years(symbols: list[str], years: list[int], end: str, client=None) -> dict[str, dict[int, float]]:
    """Cost estimate (free, downloads nothing) for the last N years of 1-minute data ending at `end`, per symbol."""
    client = get_client(client)
    end_ts = pd.Timestamp(end)
    out: dict[str, dict[int, float]] = {}
    for s in symbols:
        out[s] = {}
        for n in years:
            start = (end_ts - pd.DateOffset(years=int(n))).strftime("%Y-%m-%d")
            out[s][int(n)] = estimate_cost([s], start, end_ts.strftime("%Y-%m-%d"), client)[0].cost_usd
    return out


def download(
    symbols: list[str],
    start: str,
    end: str,
    allow_cost_over: float | None = None,
    roll_rule: str = "volume",
    roll_adjust: str = "difference",
    client=None,
    store_root=None,
    log=print,
    note: str = "",
) -> dict[str, pd.DataFrame]:
    """Buy only the date ranges not already bought, inside Connor's spend limits, then store per-contract
    1-minute bars and rebuild the continuous series. Order: ledger check -> free estimate -> limits -> download."""
    client = get_client(client)
    limits = spend.load_limits()
    ledger_path = spend.LEDGER if store_root is None else pathlib.Path(store_root) / "spend_ledger.json"
    doc = spend.DOC if store_root is None else None
    entries = spend.read_ledger(ledger_path)
    plan, total = [], 0.0
    for s in symbols:
        missing = spend.missing_ranges(entries, s, SCHEMA, start, end)
        if len(missing) < 1 or missing != [(start, end)]:
            if not store.has_bars("databento", s, kind="contracts-ohlcv-1m", root=store_root):
                raise spend.SpendLimitError(
                    f"REFUSED: the ledger says {s} data was already bought, but it is not in the local store. "
                    f"Nothing was downloaded. Connor decides whether to buy it again.")
        for a, b in missing:
            cost = estimate_cost([s], a, b, client)[0].cost_usd
            plan.append((s, a, b, cost))
            total += cost
            log(f"  estimate {s} {a} to {b}: ${cost:.2f}")
        if not missing:
            log(f"  {s} {start} to {end}: already in the store, nothing to buy")
    log(f"  estimated total: ${total:.2f}  (spent so far ${spend.spent(entries):.2f}, "
        f"ceiling ${limits['ceiling_usd']:.2f})")
    if plan:
        spend.check(total, entries, limits, allow_cost_over)
    for s, a, b, cost in plan:
        data = client.timeseries.get_range(dataset=DATASET, symbols=[parent_symbol(s)], schema=SCHEMA,
                                           stype_in="parent", start=a, end=b)
        raw = normalize(data.to_df())
        # record the purchase before anything else can fail: the money is spent once get_range returns
        spend.record({"symbol": s, "schema": SCHEMA, "start": a, "end": b, "rows": int(len(raw)),
                      "cost_usd": cost, "note": note}, ledger_path, doc, limits)
        store.save_bars(raw, "databento", s, kind="contracts-ohlcv-1m", root=store_root)
        log(f"  bought {s} {a} to {b}: {len(raw):,} per-contract bars, ${cost:.2f}")
    out = {}
    for s in symbols:
        raw = store.load_bars("databento", s, kind="contracts-ohlcv-1m", root=store_root)
        cont, roll_list = rolls.build_continuous(raw, rule=roll_rule, adjust=roll_adjust)
        store.save_bars(cont, "databento", s, kind="ohlcv-1m", root=store_root, merge=False,
                        meta={"roll_rule": roll_rule, "roll_adjust": roll_adjust, "rolls": len(roll_list)})
        log(f"  stored {s}: {len(cont):,} continuous bars, {len(roll_list)} rolls")
        out[s] = cont
    return out


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Databento ohlcv frame -> [symbol, open, high, low, close, volume] with a UTC 'ts' index."""
    if "symbol" not in df.columns:
        raise ValueError("expected a 'symbol' column (to_df(map_symbols=True))")
    df = df[["symbol", "open", "high", "low", "close", "volume"]].copy()
    df = df[~df["symbol"].astype(str).str.contains("-", regex=False)]  # calendar spreads
    idx = pd.DatetimeIndex(df.index)
    df.index = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    df.index.name = "ts"
    return df.sort_index(kind="stable")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Databento loader with cost guard")
    ap.add_argument("--check-key", action="store_true", help="verify the key works without printing it")
    ap.add_argument("--symbols", nargs="+", help="root symbols, e.g. MNQ MES")
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--download", action="store_true", help="download after estimating (default: estimate only)")
    ap.add_argument("--estimate-years", nargs="+", type=int, metavar="N",
                    help="estimate only: cost of the last N years ending at --end, per symbol (e.g. 1 3 5)")
    ap.add_argument("--allow-cost-over", type=float, default=None, metavar="USD",
                    help="Connor's approval for a download above the ask-first limit, up to this amount. "
                         "It never lifts the project ceiling in config/data_spend.yaml")
    args = ap.parse_args(argv)
    try:
        client = get_client()
    except MissingKeyError as e:
        print(f"BLOCKED: {e}")
        return 2
    if args.check_key:
        client.metadata.list_datasets()
        print(f"{ENV_KEY}: OK (key accepted by Databento)")
        return 0
    if args.estimate_years:
        if not (args.symbols and args.end):
            ap.error("--estimate-years needs --symbols and --end")
        table = estimate_years(args.symbols, args.estimate_years, args.end, client)
        print("  estimated cost (USD) of 1-minute data ending " + args.end + "; nothing downloaded")
        print("  market  " + "".join(f"{str(n) + ' yr':>10}" for n in args.estimate_years))
        for s, row in table.items():
            print(f"  {s:<8}" + "".join(f"{row[n]:>10.2f}" for n in args.estimate_years))
        print("  total   " + "".join(f"{sum(r[n] for r in table.values()):>10.2f}" for n in args.estimate_years))
        return 0
    if not (args.symbols and args.start and args.end):
        ap.error("--symbols, --start and --end are required")
    cfg = load_yaml("config/research.yaml").get("data", {}).get("roll", {})
    if not args.download:
        est = estimate_cost(args.symbols, args.start, args.end, client)
        for e in est:
            print(f"  estimate {e.symbol}: ${e.cost_usd:.2f}")
        print(f"  estimated total: ${sum(e.cost_usd for e in est):.2f}  (nothing downloaded; add --download)")
        return 0
    try:
        download(args.symbols, args.start, args.end, allow_cost_over=args.allow_cost_over,
                 roll_rule=cfg.get("rule", "volume"), roll_adjust=cfg.get("adjust", "difference"), client=client)
    except CostCapError as e:
        print(str(e))
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
