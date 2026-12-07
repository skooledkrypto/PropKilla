"""Free public DAILY series used as context in Round 4 (no key, no paid API, nothing bought).

    uv run python -m data.external            # download into data/store/external/ (gitignored)

  vix    CBOE VIX index, daily close      https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv
  y10    US Treasury 10-year par yield    https://home.treasury.gov  (daily Treasury par yield curve, one file a year)

Rules:
  * A value dated D is only ever used on trading days AFTER D (`asof` below), so nothing here can look ahead.
  * `set_cutoff(day)` drops every observation after `day`. The Round 4 run sets it to the last research day, so the
    locked holdout period of these series is never read into a signal either.
"""
from __future__ import annotations

import sys
import urllib.request
from datetime import date

import numpy as np
import pandas as pd

from config.loader import resolve

DIR = "data/store/external"
VIX_URL = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"
TSY_URL = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all"
           "?type=daily_treasury_yield_curve&field_tdr_date_value={y}&page&_format=csv")
TSY_YEARS = range(2021, 2027)

_CUTOFF: list[int | None] = [None]
_CACHE: dict[str, pd.Series] = {}
_OVERRIDE: dict[str, pd.Series] = {}


def set_cutoff(day_ordinal: int | None) -> None:
    _CUTOFF[0] = None if day_ordinal is None else int(day_ordinal)
    _CACHE.clear()


def set_override(series: dict[str, pd.Series] | None) -> None:
    """Tests and synthetic runs: use these series (index = date ordinal) instead of the downloaded files."""
    _OVERRIDE.clear()
    _OVERRIDE.update(series or {})
    _CACHE.clear()


def _get(url: str, dest) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        dest.write_bytes(r.read())


def download() -> None:
    d = resolve(DIR)
    d.mkdir(parents=True, exist_ok=True)
    _get(VIX_URL, d / "vix.csv")
    for y in TSY_YEARS:
        _get(TSY_URL.format(y=y), d / f"tsy_{y}.csv")


def _ordinals(dates: pd.Series) -> np.ndarray:
    return np.array([x.toordinal() for x in pd.to_datetime(dates, format="%m/%d/%Y").dt.date], dtype=np.int64)


def _read(name: str) -> pd.Series:
    d = resolve(DIR)
    if name == "vix":
        df = pd.read_csv(d / "vix.csv")
        s = pd.Series(df["CLOSE"].to_numpy(dtype=float), index=_ordinals(df["DATE"]))
    elif name == "y10":
        parts = [pd.read_csv(d / f"tsy_{y}.csv") for y in TSY_YEARS if (d / f"tsy_{y}.csv").exists()]
        df = pd.concat(parts, ignore_index=True)
        s = pd.Series(pd.to_numeric(df["10 Yr"], errors="coerce").to_numpy(dtype=float), index=_ordinals(df["Date"]))
    else:
        raise KeyError(name)
    return s[~s.index.duplicated()].sort_index().dropna()


def series(name: str) -> pd.Series:
    """Daily values indexed by date ordinal, cut at the cutoff."""
    if name not in _CACHE:
        s = _OVERRIDE[name] if name in _OVERRIDE else _read(name)
        if _CUTOFF[0] is not None:
            s = s[s.index <= _CUTOFF[0]]
        _CACHE[name] = s
    return _CACHE[name]


def asof(values: pd.Series, days: np.ndarray) -> pd.Series:
    """For each trading-day ordinal in `days`: the last value dated STRICTLY BEFORE that day (NaN if none)."""
    idx = values.index.to_numpy(dtype=np.int64)
    pos = np.searchsorted(idx, np.asarray(days, dtype=np.int64), side="left") - 1
    out = np.where(pos >= 0, values.to_numpy(dtype=float)[np.clip(pos, 0, max(len(idx) - 1, 0))], np.nan) if len(idx) else np.full(len(days), np.nan)
    return pd.Series(out, index=np.asarray(days))


def synthetic(days: np.ndarray, seed: int = 0) -> dict[str, pd.Series]:
    """Made-up series for plumbing runs on synthetic bars."""
    rng = np.random.default_rng(seed)
    d = np.arange(int(days[0]) - 60, int(days[-1]) + 1)
    d = d[[date.fromordinal(int(x)).weekday() < 5 for x in d]]
    return {"vix": pd.Series(18 * np.exp(np.cumsum(rng.normal(0, 0.06, len(d)))), index=d).clip(9, 80),
            "y10": pd.Series(3.0 + np.cumsum(rng.normal(0, 0.06, len(d))), index=d)}


if __name__ == "__main__":
    download()
    for n in ("vix", "y10"):
        s = _read(n)
        print(n, len(s), date.fromordinal(int(s.index[0])), date.fromordinal(int(s.index[-1])))
    sys.exit(0)
