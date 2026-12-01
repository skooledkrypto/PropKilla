"""Local Parquet store for bars: data/store/<source>/<symbol>/<kind>.parquet (gitignored).

source: "synthetic" or "databento". kind: e.g. "ohlcv-1m" (continuous) or "contracts-ohlcv-1m" (per contract).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from config.loader import ROOT

STORE_DIR = ROOT / "data" / "store"
BAR_COLUMNS = ["open", "high", "low", "close", "volume"]


class StoreError(ValueError):
    pass


def _path(source: str, symbol: str, kind: str, root: Path | None = None) -> Path:
    return (root or STORE_DIR) / source / symbol / f"{kind}.parquet"


def validate_bars(df: pd.DataFrame) -> None:
    missing = [c for c in BAR_COLUMNS if c not in df.columns]
    if missing:
        raise StoreError(f"bars missing columns {missing}")
    if not isinstance(df.index, pd.DatetimeIndex) or df.index.tz is None:
        raise StoreError("bars index must be a tz-aware DatetimeIndex")
    if "symbol" not in df.columns:
        if not df.index.is_monotonic_increasing:
            raise StoreError("bars index must be sorted")
        if df.index.has_duplicates:
            raise StoreError("bars index has duplicate timestamps")
    if len(df) and ((df["high"] < df["low"]).any() or (df["high"] < df[["open", "close"]].max(axis=1)).any()
                    or (df["low"] > df[["open", "close"]].min(axis=1)).any()):
        raise StoreError("bars have inconsistent OHLC values")


def save_bars(df: pd.DataFrame, source: str, symbol: str, kind: str = "ohlcv-1m", root: Path | None = None,
              merge: bool = True, meta: dict | None = None) -> Path:
    validate_bars(df)
    p = _path(source, symbol, kind, root)
    p.parent.mkdir(parents=True, exist_ok=True)
    df = df.copy()
    df.index = df.index.tz_convert("UTC")
    df.index.name = "ts"
    if merge and p.exists():
        old = pd.read_parquet(p)
        df = pd.concat([old, df])
        keys = ["ts", "symbol"] if "symbol" in df.columns else ["ts"]
        df = df.reset_index().drop_duplicates(subset=keys, keep="last").set_index("ts").sort_index(kind="stable")
    df.to_parquet(p)
    info = {"source": source, "symbol": symbol, "kind": kind, "rows": int(len(df)),
            "start": str(df.index.min()), "end": str(df.index.max()),
            "written": datetime.now(timezone.utc).isoformat(), **(meta or {})}
    p.with_suffix(".json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return p


def has_bars(source: str, symbol: str, kind: str = "ohlcv-1m", root: Path | None = None) -> bool:
    return _path(source, symbol, kind, root).exists()


def load_bars(source: str, symbol: str, kind: str = "ohlcv-1m", start=None, end=None,
              root: Path | None = None) -> pd.DataFrame:
    p = _path(source, symbol, kind, root)
    if not p.exists():
        raise FileNotFoundError(f"no stored bars at {p}")
    df = pd.read_parquet(p)
    if start is not None:
        df = df[df.index >= _utc(start)]
    if end is not None:
        df = df[df.index < _utc(end)]
    return df


def _utc(t) -> pd.Timestamp:
    t = pd.Timestamp(t)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
