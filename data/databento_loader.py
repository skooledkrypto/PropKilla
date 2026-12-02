"""Databento historical loader (research data only).

Safety:
  * The API key is read from the environment / gitignored .env (DATABENTO_API_KEY). It is never printed.
  * Every download is preceded by a cost estimate (metadata.get_cost, which is free).
  * Any request estimated above the cap (default $10) is refused unless allow_cost_over is set.

CLI:
  uv run python -m data.databento_loader --check-key
  uv run python -m data.databento_loader --symbols MNQ MES --start 2024-01-01 --end 2024-02-01            # estimate only
  uv run python -m data.databento_loader --symbols MNQ MES --start 2024-01-01 --end 2024-02-01 --download
  ... --download --allow-cost-over 25      # raise the cap for this run (Connor's call)
"""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass

import pandas as pd
from dotenv import load_dotenv

from config.loader import ROOT, load_yaml
from data import rolls, store

DATASET = "GLBX.MDP3"
SCHEMA = "ohlcv-1m"
DEFAULT_COST_CAP_USD = 10.0
ENV_KEY = "DATABENTO_API_KEY"


class MissingKeyError(RuntimeError):
    pass


class CostCapError(RuntimeError):
    pass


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
    cost_cap_usd: float = DEFAULT_COST_CAP_USD,
    allow_cost_over: float | None = None,
    roll_rule: str = "volume",
    roll_adjust: str = "difference",
    client=None,
    store_root=None,
    log=print,
) -> dict[str, pd.DataFrame]:
    """Estimate, enforce the cost cap, download per-contract 1-minute bars, build and store continuous series."""
    client = get_client(client)
    estimates = estimate_cost(symbols, start, end, client)
    total = sum(e.cost_usd for e in estimates)
    for e in estimates:
        log(f"  estimate {e.symbol}: ${e.cost_usd:.2f}")
    log(f"  estimated total: ${total:.2f}")
    cap = cost_cap_usd if allow_cost_over is None else max(cost_cap_usd, allow_cost_over)
    if total > cap:
        raise CostCapError(
            f"Estimated cost ${total:.2f} exceeds the cap of ${cap:.2f}. Nothing was downloaded. "
            f"Re-run with --allow-cost-over {total:.0f} only if Connor approves the spend.")
    out = {}
    for s in symbols:
        data = client.timeseries.get_range(dataset=DATASET, symbols=[parent_symbol(s)], schema=SCHEMA,
                                           stype_in="parent", start=start, end=end)
        raw = normalize(data.to_df())
        store.save_bars(raw, "databento", s, kind="contracts-ohlcv-1m", root=store_root)
        cont, roll_list = rolls.build_continuous(raw, rule=roll_rule, adjust=roll_adjust)
        store.save_bars(cont, "databento", s, kind="ohlcv-1m", root=store_root,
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
                    help=f"raise the ${DEFAULT_COST_CAP_USD:.0f} cost cap to this amount for this run")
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
        print(f"REFUSED: {e}")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
