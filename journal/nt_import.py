"""Import NinjaTrader 8 trade exports (Strategy Analyzer "Trades" tab, or Trade Performance > Trades).

In NinjaTrader: right-click the Trades grid > Export > CSV.

The exact column names depend on the NinjaTrader version and language, and NinjaTrader formats numbers
and dates with the Windows regional settings. The importer therefore:
  * sniffs the delimiter (comma or semicolon),
  * maps headers through an alias table (case and punctuation insensitive),
  * parses currency like "$1,234.50", "($50.00)", "-50,00 $", "1.234,50",
  * takes the timestamps' time zone as an argument (NinjaTrader shows platform-local time).
If a required column cannot be found it fails with the list of headers it saw, so the alias table can be
extended. The header names below were written from NinjaTrader's documentation, not from a real export:
see docs/KNOWN_ISSUES.md.

    uv run python -m journal.nt_import export.csv --source nt_sim --tz America/Chicago
"""
from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from pathlib import Path

import pandas as pd

from journal import schema

ALIASES = {
    "instrument": ["instrument"],
    "account": ["account"],
    "strategy": ["strategy"],
    "side": ["marketpos", "marketposition", "position", "direction"],
    "qty": ["qty", "quantity"],
    "entry_price": ["entryprice"],
    "exit_price": ["exitprice"],
    "entry_time": ["entrytime"],
    "exit_time": ["exittime"],
    "exit_reason": ["exitname"],
    "net_pnl": ["profit", "netprofit", "profitcurrency"],
    "commission": ["commission"],
    "mae_usd": ["mae"],
    "mfe_usd": ["mfe"],
}
REQUIRED = ["instrument", "side", "qty", "entry_price", "exit_price", "entry_time", "exit_time", "net_pnl"]


class ImportError_(ValueError):
    pass


def _key(h: str) -> str:
    return re.sub(r"[^a-z]", "", str(h).lower())


def parse_number(v) -> float:
    """Parse NinjaTrader-formatted numbers and currency in either decimal convention."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return float("nan")
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if not s:
        return float("nan")
    neg = s.startswith("(") and s.endswith(")") or s.startswith("-") or s.endswith("-")
    s = re.sub(r"[^\d,.\-]", "", s).replace("-", "")
    if not s:
        return float("nan")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", "") if _looks_thousands(s) else s.replace(",", ".")
    x = float(s)
    return -x if neg else x


def _looks_thousands(s: str) -> bool:
    """'1,234' is ambiguous. Treat a single comma followed by exactly 3 digits as a thousands separator."""
    return re.fullmatch(r"\d{1,3}(,\d{3})+", s) is not None


def read_nt_trades(path_or_text, tz: str = "America/Chicago", dayfirst: bool = False) -> pd.DataFrame:
    """Return trades with the canonical column names (not yet normalised to the journal schema)."""
    text = Path(path_or_text).read_text(encoding="utf-8-sig") if isinstance(path_or_text, Path) or (
        isinstance(path_or_text, str) and "\n" not in path_or_text and Path(path_or_text).exists()) else str(path_or_text)
    first = text.splitlines()[0] if text.strip() else ""
    delim = ";" if first.count(";") > first.count(",") else ","
    raw = pd.read_csv(io.StringIO(text), sep=delim, dtype=str, quoting=csv.QUOTE_MINIMAL, keep_default_na=False)
    lookup = {_key(c): c for c in raw.columns}
    cols = {}
    for name, aliases in ALIASES.items():
        hit = next((lookup[a] for a in aliases if a in lookup), None)
        if hit is not None:
            cols[name] = hit
    missing = [r for r in REQUIRED if r not in cols]
    if missing:
        raise ImportError_(f"export is missing columns {missing}. Headers found: {list(raw.columns)}. "
                           f"Extend ALIASES in journal/nt_import.py.")
    raw = raw[raw[cols["entry_time"]].astype(str).str.strip() != ""]      # drop summary / blank rows
    out = pd.DataFrame(index=raw.index)
    out["instrument"] = raw[cols["instrument"]].str.strip().str.split().str[0]     # "MNQ 03-27" -> "MNQ"
    out["contract"] = raw[cols["instrument"]].str.strip()
    side = raw[cols["side"]].str.strip().str.lower()
    bad = ~side.isin(["long", "short"])
    if bad.any():
        raise ImportError_(f"unrecognised market position values: {sorted(side[bad].unique())}")
    out["side"] = side.map({"long": 1, "short": -1}).astype(int)
    out["qty"] = raw[cols["qty"]].map(parse_number).astype(int)
    for c in ("entry_price", "exit_price", "net_pnl"):
        out[c] = raw[cols[c]].map(parse_number)
    for c in ("commission", "mae_usd", "mfe_usd"):
        out[c] = raw[cols[c]].map(parse_number) if c in cols else float("nan")
    if "mae_usd" in cols:
        out["mae_usd"] = -out["mae_usd"].abs()          # NinjaTrader reports MAE as a positive number
    out["gross_pnl"] = out["net_pnl"] + out["commission"].fillna(0.0)
    for c in ("entry_time", "exit_time"):
        t = pd.to_datetime(raw[cols[c]].str.strip(), dayfirst=dayfirst, format="mixed")
        out[c] = t.dt.tz_localize(tz, ambiguous="NaT", nonexistent="NaT").dt.tz_convert("UTC")
        if out[c].isna().any():
            raise ImportError_(f"could not place some {c} values in time zone {tz} (daylight-saving edge?)")
    out["exit_reason"] = raw[cols["exit_reason"]].str.strip() if "exit_reason" in cols else ""
    for c in ("account", "strategy"):
        out[c] = raw[cols[c]].str.strip() if c in cols else ""
    return out.sort_values("entry_time").reset_index(drop=True)


def import_file(path: str | Path, source: str, tz: str = "America/Chicago", db=schema.DEFAULT_DB,
                dayfirst: bool = False) -> tuple[pd.DataFrame, int]:
    trades = schema.normalize(read_nt_trades(Path(path), tz=tz, dayfirst=dayfirst), source=source)
    return trades, schema.insert_trades(trades, db)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Import a NinjaTrader trades export into the journal")
    ap.add_argument("path")
    ap.add_argument("--source", required=True, choices=["nt_analyzer", "nt_sim", "nt_live"])
    ap.add_argument("--tz", default="America/Chicago", help="time zone NinjaTrader displays (Tools > Options > General)")
    ap.add_argument("--dayfirst", action="store_true", help="dates are day/month/year")
    args = ap.parse_args(argv)
    trades, added = import_file(args.path, args.source, tz=args.tz, dayfirst=args.dayfirst)
    print(f"read {len(trades)} trades, {added} new rows added to the journal")
    return 0


if __name__ == "__main__":
    sys.exit(main())
