"""FREE cost estimates for order-flow data (Round 3, Track B). Calls Databento's metadata.get_cost only: nothing is
downloaded and nothing is billed. Writes data/orderflow_costs.json; docs/ORDER_FLOW_COSTS.md is built from it.

    uv run python -m data.orderflow_costs

Symbols are requested as the lead-month continuous contract (`MNQ.v.0`: the contract with the highest volume on
the previous day, unadjusted prices), which is what a pipeline joined to our 1-minute bars needs. The parent
symbol (`MNQ.FUT`: every expiry plus calendar spreads) is estimated for one period as a comparison.
"""
from __future__ import annotations

import json
import sys

import pandas as pd

from config.loader import ROOT
from data.databento_loader import DATASET, get_client

SCHEMAS = ("trades", "tbbo", "bbo-1m", "mbp-1")
SYMBOLS = ("MES", "MNQ", "M2K", "MYM", "MCL")
PERIODS = {"3 months": 3, "6 months": 6, "1 year": 12, "2 years": 24}
END = "2026-12-01"
OUT = ROOT / "data" / "orderflow_costs.json"


def estimate(client, symbol: str, schema: str, start: str, end: str, stype: str = "continuous") -> float:
    sym = f"{symbol}.v.0" if stype == "continuous" else f"{symbol}.FUT"
    return float(client.metadata.get_cost(dataset=DATASET, symbols=[sym], schema=schema, stype_in=stype, start=start, end=end))


def main() -> int:
    client = get_client()
    end = pd.Timestamp(END)
    out = {"end": END, "dataset": DATASET, "symbology": "continuous lead month (ROOT.v.0)", "costs": {}, "parent_1y": {}, "errors": []}
    for schema in SCHEMAS:
        for sym in SYMBOLS:
            for label, months in PERIODS.items():
                start = (end - pd.DateOffset(months=months)).strftime("%Y-%m-%d")
                try:
                    c = estimate(client, sym, schema, start, END)
                    out["costs"].setdefault(schema, {}).setdefault(sym, {})[label] = c
                    print(f"  {schema:<7} {sym:<4} {label:<9} ${c:9.2f}")
                except Exception as e:                      # logged, skipped, the run continues
                    out["errors"].append(f"{schema} {sym} {label}: {type(e).__name__}: {e}")
                    print(f"  {schema} {sym} {label}: ERROR {type(e).__name__}")
            try:
                start = (end - pd.DateOffset(months=12)).strftime("%Y-%m-%d")
                out["parent_1y"].setdefault(schema, {})[sym] = estimate(client, sym, schema, start, END, "parent")
            except Exception as e:
                out["errors"].append(f"{schema} {sym} parent 1 year: {type(e).__name__}: {e}")
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"written {OUT}; {len(out['errors'])} errors")
    return 0


if __name__ == "__main__":
    sys.exit(main())
