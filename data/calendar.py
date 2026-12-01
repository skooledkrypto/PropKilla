"""CME Globex trading calendar (rule-based approximation).

Trading day D runs from 17:00 CT on the previous calendar day to 16:00 CT on D.
Holiday handling is computed from rules, not downloaded from CME, so treat it as an approximation:
  * full closes: New Year's Day, Good Friday, Christmas Day (observed dates)
  * early closes (12:00 CT): MLK, Presidents' Day, Memorial Day, Juneteenth, Independence Day,
    Labor Day, Thanksgiving; (12:15 CT): day after Thanksgiving, Christmas Eve
Verify against the official CME holiday calendar before relying on holiday sessions (see docs/KNOWN_ISSUES.md).
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

CT = ZoneInfo("America/Chicago")
UTC = ZoneInfo("UTC")
SESSION_OPEN = time(17, 0)   # previous calendar day
SESSION_CLOSE = time(16, 0)
_SHIFT = timedelta(hours=7)  # 17:00 CT + 7h = midnight of the trading day


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    d = date(year, month, 1)
    d += timedelta(days=(weekday - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def _last_weekday(year: int, month: int, weekday: int) -> date:
    d = date(year, month + 1, 1) - timedelta(days=1) if month < 12 else date(year, 12, 31)
    return d - timedelta(days=(d.weekday() - weekday) % 7)


def _easter(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def _observed(d: date) -> date:
    if d.weekday() == 5:
        return d - timedelta(days=1)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d


@lru_cache(maxsize=None)
def holidays(year: int) -> dict[date, time | None]:
    """Map of date -> early close time (CT), or None for a full close."""
    thanksgiving = _nth_weekday(year, 11, 3, 4)
    out: dict[date, time | None] = {
        _observed(date(year, 1, 1)): None,
        _easter(year) - timedelta(days=2): None,
        _observed(date(year, 12, 25)): None,
        _nth_weekday(year, 1, 0, 3): time(12, 0),
        _nth_weekday(year, 2, 0, 3): time(12, 0),
        _last_weekday(year, 5, 0): time(12, 0),
        _observed(date(year, 6, 19)): time(12, 0),
        _observed(date(year, 7, 4)): time(12, 0),
        _nth_weekday(year, 9, 0, 1): time(12, 0),
        thanksgiving: time(12, 0),
        thanksgiving + timedelta(days=1): time(12, 15),
    }
    eve = date(year, 12, 24)
    if eve.weekday() < 5 and eve not in out:
        out[eve] = time(12, 15)
    return out


def is_trading_day(d: date) -> bool:
    if d.weekday() >= 5:
        return False
    return holidays(d.year).get(d, time(0)) is not None


def session_close_time(d: date) -> time:
    return holidays(d.year).get(d) or SESSION_CLOSE


def session_bounds(d: date) -> tuple[datetime, datetime]:
    """(open, close) of trading day d as tz-aware UTC datetimes."""
    if not is_trading_day(d):
        raise ValueError(f"{d} is not a trading day")
    open_ct = datetime.combine(d - timedelta(days=1), SESSION_OPEN, tzinfo=CT)
    close_ct = datetime.combine(d, session_close_time(d), tzinfo=CT)
    return open_ct.astimezone(UTC), close_ct.astimezone(UTC)


def trading_day_of(ts: datetime) -> date | None:
    """Trading day a timestamp belongs to, or None if the market is closed at that moment."""
    if ts.tzinfo is None:
        raise ValueError("timestamp must be tz-aware")
    local = ts.astimezone(CT)
    d = (local + _SHIFT).date()
    if not is_trading_day(d):
        return None
    o, c = session_bounds(d)
    return d if o <= ts < c else None


def is_open(ts: datetime) -> bool:
    return trading_day_of(ts) is not None


def trading_days(start: date, end: date) -> list[date]:
    """Trading days in [start, end], inclusive."""
    out, d = [], start
    while d <= end:
        if is_trading_day(d):
            out.append(d)
        d += timedelta(days=1)
    return out


def next_trading_day(d: date) -> date:
    d += timedelta(days=1)
    while not is_trading_day(d):
        d += timedelta(days=1)
    return d


# ------------------------------------------------------------- vectorized helpers
def to_ct(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    if index.tz is None:
        raise ValueError("index must be tz-aware")
    return index.tz_convert(CT)


def trading_day_ordinals(index: pd.DatetimeIndex) -> np.ndarray:
    """Trading-day label (proleptic ordinal) for each timestamp: local time + 7h, date part.
    Does not check holidays; bars that exist are assumed to be inside a session."""
    shifted = (to_ct(index).tz_localize(None) + pd.Timedelta(hours=7)).normalize()
    return ((shifted - pd.Timestamp("1970-01-01")) // pd.Timedelta(days=1)).to_numpy().astype(np.int64) + 719163


def minute_of_day_ct(index: pd.DatetimeIndex) -> np.ndarray:
    local = to_ct(index)
    return (local.hour * 60 + local.minute).to_numpy().astype(np.int64)


def hhmm_to_minute(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)
