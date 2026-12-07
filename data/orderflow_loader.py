"""Order-flow PILOT download (Round 3, Track B): one small tick sample, inside Connor's limits.

Connor's rule for this run: at most $8 of the remaining Databento credits on ONE sample. Enforced here on top of
the normal spend guard (data/spend.py): the ledger total of every tick-schema purchase can never pass PILOT_CAP_USD.
Order: ledger check -> free estimate -> limits -> download to a file -> ledger entry -> Parquet.

    uv run python -m data.orderflow_loader --symbol M2K --schema tbbo --start 2025-08-01 --end 2025-11-01            # estimate only
    uv run python -m data.orderflow_loader --symbol M2K --schema tbbo --start 2025-08-01 --end 2025-11-01 --download

The sample is the lead-month continuous contract (`M2K.v.0`). The raw DBN file and the Parquet copy go to
data/store/databento/<symbol>/ (gitignored). Research data only: the live bot must compute order flow from
NinjaTrader's own feed (TradeDay's data-feed rule).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from data import spend, store
from data.databento_loader import DATASET, MissingKeyError, get_client

PILOT_CAP_USD = 8.00                       # Connor, 2026-12-06: never exceed $8 on the order-flow pilot
TICK_SCHEMAS = ("trades", "tbbo", "mbp-1", "bbo-1m")
KEEP = ["ts_event", "instrument_id", "side", "price", "size", "flags", "sequence", "bid_px_00", "ask_px_00", "bid_sz_00", "ask_sz_00"]


def tick_path(symbol: str, schema: str, root: Path | None = None) -> Path:
    return (root or store.STORE_DIR) / "databento" / symbol / f"{schema}-pilot.parquet"


def pilot_spent(entries: list[dict]) -> float:
    return round(sum(float(e["cost_usd"]) for e in entries if e["schema"] in TICK_SCHEMAS), 6)


def check_pilot(estimate: float, entries: list[dict]) -> None:
    done = pilot_spent(entries)
    if done + estimate > PILOT_CAP_USD + 1e-9:
        raise spend.SpendLimitError(f"REFUSED: order-flow pilot would reach ${done + estimate:.2f}; Connor's cap is "
                                    f"${PILOT_CAP_USD:.2f} (already spent on tick data: ${done:.2f}). Nothing was downloaded.")


def load_ticks(symbol: str, schema: str = "tbbo", root: Path | None = None) -> pd.DataFrame:
    return pd.read_parquet(tick_path(symbol, schema, root))


def download_pilot(symbol: str, schema: str, start: str, end: str, client=None, root: Path | None = None, log=print,
                   ledger_path: Path | None = None, doc: Path | None = spend.DOC) -> pd.DataFrame | None:
    if schema not in TICK_SCHEMAS:
        raise ValueError(f"schema must be one of {TICK_SCHEMAS}")
    client = get_client(client)
    limits = spend.load_limits()
    ledger_path = ledger_path or spend.LEDGER
    entries = spend.read_ledger(ledger_path)
    if spend.missing_ranges(entries, symbol, schema, start, end) != [(start, end)]:
        raise spend.SpendLimitError(f"REFUSED: part of {symbol} {schema} {start} to {end} is already in the ledger. Nothing is bought twice.")
    sym = f"{symbol}.v.0"
    cost = float(client.metadata.get_cost(dataset=DATASET, symbols=[sym], schema=schema, stype_in="continuous", start=start, end=end))
    log(f"  estimate {sym} {schema} {start} to {end}: ${cost:.2f} (tick data bought so far ${pilot_spent(entries):.2f}, "
        f"pilot cap ${PILOT_CAP_USD:.2f}; all data ${spend.spent(entries):.2f} of ${limits['ceiling_usd']:.2f})")
    check_pilot(cost, entries)
    spend.check(cost, entries, limits, approved_up_to=PILOT_CAP_USD)      # Connor pre-approved the pilot up to $8
    out = tick_path(symbol, schema, root)
    out.parent.mkdir(parents=True, exist_ok=True)
    dbn = out.with_suffix(".dbn.zst")
    data = client.timeseries.get_range(dataset=DATASET, symbols=[sym], schema=schema, stype_in="continuous", start=start, end=end, path=str(dbn))
    # the money is spent once get_range returns: record it before anything else can fail
    spend.record({"symbol": symbol, "schema": schema, "start": start, "end": end, "rows": None, "cost_usd": cost,
                  "note": f"order-flow pilot, {sym} (Round 3 Track B; Connor's cap $8)"}, ledger_path, doc, limits)
    df = data.to_df()
    df = df[[c for c in KEEP if c in df.columns]]
    df.index.name = "ts_recv"
    df.to_parquet(out)
    log(f"  bought {sym} {schema}: {len(df):,} rows, ${cost:.2f} -> {out}")
    return df


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Order-flow pilot download with the $8 cap")
    ap.add_argument("--symbol", required=True)
    ap.add_argument("--schema", default="tbbo", choices=TICK_SCHEMAS)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--download", action="store_true", help="download after estimating (default: estimate only)")
    a = ap.parse_args(argv)
    try:
        client = get_client()
    except MissingKeyError as e:
        print(f"BLOCKED: {e}")
        return 2
    if not a.download:
        c = float(client.metadata.get_cost(dataset=DATASET, symbols=[f"{a.symbol}.v.0"], schema=a.schema, stype_in="continuous",
                                           start=a.start, end=a.end))
        print(f"  estimate {a.symbol}.v.0 {a.schema} {a.start} to {a.end}: ${c:.2f} (nothing downloaded; add --download)")
        return 0
    try:
        download_pilot(a.symbol, a.schema, a.start, a.end, client)
    except spend.SpendLimitError as e:
        print(str(e))
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
