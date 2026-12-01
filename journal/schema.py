"""Trade journal: one canonical trade-log schema and a small SQLite store (journal/trades.sqlite, gitignored).

Every source (Python backtest, NinjaTrader Strategy Analyzer export, NinjaTrader live/sim account export)
is normalised to JOURNAL_COLUMNS so results can be compared like for like.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from config.loader import ROOT
from data import calendar as cal

DEFAULT_DB = ROOT / "journal" / "trades.sqlite"

JOURNAL_COLUMNS = [
    "source",        # backtest | nt_analyzer | nt_sim | nt_live
    "account", "strategy", "instrument",
    "side",          # +1 long, -1 short
    "qty",
    "entry_time", "exit_time",      # UTC, ISO 8601
    "entry_price", "exit_price",
    "gross_pnl", "commission", "net_pnl",
    "mae_usd", "mfe_usd",           # may be null if the source does not report them
    "exit_reason",
    "trading_day",                  # CME trading-day ordinal (17:00 CT rollover)
]

DDL = """
CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL, account TEXT, strategy TEXT, instrument TEXT NOT NULL,
    side INTEGER NOT NULL CHECK (side IN (1, -1)), qty INTEGER NOT NULL CHECK (qty > 0),
    entry_time TEXT NOT NULL, exit_time TEXT NOT NULL,
    entry_price REAL NOT NULL, exit_price REAL NOT NULL,
    gross_pnl REAL, commission REAL, net_pnl REAL NOT NULL,
    mae_usd REAL, mfe_usd REAL, exit_reason TEXT, trading_day INTEGER,
    imported_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (source, account, strategy, instrument, entry_time, side, qty)
);
CREATE INDEX IF NOT EXISTS trades_day ON trades (source, trading_day);
"""


def normalize(df: pd.DataFrame, source: str, account: str = "", strategy: str | None = None) -> pd.DataFrame:
    """Coerce a trade frame to JOURNAL_COLUMNS. Accepts the backtest engine's trade list as-is."""
    out = pd.DataFrame(index=df.index)
    out["source"] = source
    out["account"] = df["account"] if "account" in df else account
    out["strategy"] = strategy if strategy is not None else (df["strategy"] if "strategy" in df else "")
    out["instrument"] = df["instrument"]
    out["side"] = df["side"].astype(int)
    out["qty"] = df["qty"].astype(int)
    for c in ("entry_time", "exit_time"):
        t = pd.to_datetime(df[c], utc=True)
        out[c] = t
    for c in ("entry_price", "exit_price", "net_pnl"):
        out[c] = df[c].astype(float)
    for c in ("gross_pnl", "commission", "mae_usd", "mfe_usd"):
        out[c] = df[c].astype(float) if c in df else float("nan")
    out["exit_reason"] = df["exit_reason"].astype(str) if "exit_reason" in df else ""
    out["trading_day"] = df["trading_day"].astype(int) if "trading_day" in df else \
        cal.trading_day_ordinals(pd.DatetimeIndex(out["entry_time"]))
    if (out["exit_time"] < out["entry_time"]).any():
        raise ValueError("trade with exit before entry")
    return out[JOURNAL_COLUMNS].reset_index(drop=True)


def connect(db: str | Path = DEFAULT_DB) -> sqlite3.Connection:
    db = Path(db)
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db)
    con.executescript(DDL)
    return con


def insert_trades(df: pd.DataFrame, db: str | Path = DEFAULT_DB) -> int:
    """Insert normalised trades; duplicates (same source/account/strategy/instrument/entry/side/qty) are skipped."""
    if list(df.columns) != JOURNAL_COLUMNS:
        raise ValueError("call normalize() first")
    rows = df.copy()
    for c in ("entry_time", "exit_time"):
        rows[c] = pd.to_datetime(rows[c], utc=True).dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    rows = rows.astype(object).where(rows.notna(), None)
    con = connect(db)
    try:
        before = con.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
        con.executemany(f"INSERT OR IGNORE INTO trades ({', '.join(JOURNAL_COLUMNS)}) VALUES ({', '.join('?' * len(JOURNAL_COLUMNS))})",
                        rows.values.tolist())
        con.commit()
        return con.execute("SELECT COUNT(*) FROM trades").fetchone()[0] - before
    finally:
        con.close()


def load_trades(source: str | None = None, db: str | Path = DEFAULT_DB, start=None, end=None) -> pd.DataFrame:
    con = connect(db)
    try:
        q, args = f"SELECT {', '.join(JOURNAL_COLUMNS)} FROM trades WHERE 1=1", []
        if source:
            q += " AND source = ?"
            args.append(source)
        if start:
            q += " AND entry_time >= ?"
            args.append(pd.Timestamp(start, tz="UTC").strftime("%Y-%m-%dT%H:%M:%S.%fZ"))
        if end:
            q += " AND entry_time < ?"
            args.append(pd.Timestamp(end, tz="UTC").strftime("%Y-%m-%dT%H:%M:%S.%fZ"))
        df = pd.read_sql_query(q + " ORDER BY entry_time", con, params=args)
    finally:
        con.close()
    for c in ("entry_time", "exit_time"):
        df[c] = pd.to_datetime(df[c], utc=True)
    return df
