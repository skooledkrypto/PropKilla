"""Array view of a bar DataFrame, with the session fields the engine and strategies need."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from config.loader import Instrument
from data import calendar as cal

SESSION_OPEN_MINUTE = 17 * 60  # 17:00 CT


def session_minute(hhmm: str) -> int:
    """Minutes since the 17:00 CT session open for a CT clock time (17:00 -> 0, 08:30 -> 930, 15:50 -> 1370)."""
    return (cal.hhmm_to_minute(hhmm) - SESSION_OPEN_MINUTE) % 1440


@dataclass
class Bars:
    index: pd.DatetimeIndex
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray
    day: np.ndarray      # trading-day ordinal
    smin: np.ndarray     # minutes since 17:00 CT session open, at the bar's open
    instrument: Instrument
    bar_minutes: int

    def __len__(self) -> int:
        return len(self.close)

    @classmethod
    def from_df(cls, df: pd.DataFrame, instrument: Instrument, bar_minutes: int = 1) -> "Bars":
        if not df.index.is_monotonic_increasing or df.index.has_duplicates:
            raise ValueError("bars must be sorted with unique timestamps")
        f = lambda c: df[c].to_numpy(dtype=np.float64)
        return cls(
            index=df.index, open=f("open"), high=f("high"), low=f("low"), close=f("close"), volume=f("volume"),
            day=cal.trading_day_ordinals(df.index),
            smin=(cal.minute_of_day_ct(df.index) - SESSION_OPEN_MINUTE) % 1440,
            instrument=instrument, bar_minutes=bar_minutes,
        )

    def slice_days(self, days: np.ndarray | list) -> "Bars":
        """Bars restricted to a set of trading-day ordinals (contiguous ranges expected)."""
        mask = np.isin(self.day, np.asarray(days))
        return Bars(self.index[mask], self.open[mask], self.high[mask], self.low[mask], self.close[mask],
                    self.volume[mask], self.day[mask], self.smin[mask], self.instrument, self.bar_minutes)

    def unique_days(self) -> np.ndarray:
        return np.unique(self.day)
