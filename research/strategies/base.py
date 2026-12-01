"""Pluggable strategy interface.

A strategy:
  * gets ALL of its parameters from config (config/strategies.yaml); `PARAMS` lists the required names,
  * precomputes causal indicators in prepare() (bar i may only use bars <= i; tests enforce this),
  * returns a Signal from on_bar(i) when it wants to enter on the next bar's open,
  * may return True from exit_signal(i, pos) to exit at the next bar's open,
  * may return candidates(): sorted bar indices where on_bar can fire, so the engine can skip idle bars.

The strategies in this package are TEST SUBJECTS for the pipeline, not recommendations.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np
import pandas as pd

from config.loader import Instrument
from research.backtest.bars import Bars, session_minute
from research.backtest.engine import Signal

REGISTRY: dict[str, type["Strategy"]] = {}


def register(cls):
    if cls.name in REGISTRY:
        raise ValueError(f"duplicate strategy name {cls.name}")
    REGISTRY[cls.name] = cls
    return cls


def build_strategy(name: str, params: dict, instrument: Instrument) -> "Strategy":
    if name not in REGISTRY:
        raise KeyError(f"unknown strategy {name!r}; registered: {sorted(REGISTRY)}")
    return REGISTRY[name](params, instrument)


class Strategy(ABC):
    name: str = ""
    PARAMS: tuple[str, ...] = ()          # required parameter names
    COMMON: tuple[str, ...] = ("qty", "entry_start", "entry_end", "max_trades_per_day")

    def __init__(self, params: dict, instrument: Instrument):
        required = set(self.PARAMS) | set(self.COMMON)
        missing = required - set(params)
        if missing:
            raise ValueError(f"{self.name}: missing params {sorted(missing)} (all parameters must come from config)")
        unknown = set(params) - required
        if unknown:
            raise ValueError(f"{self.name}: unknown params {sorted(unknown)}")
        self.p = dict(params)
        self.instrument = instrument
        self.bars: Bars | None = None
        self._day_trades: dict[int, int] = {}

    # ---- helpers
    def _window(self, bars: Bars) -> np.ndarray:
        """Mask of bars inside the configured entry window. 'rth_start'/'rth_end' resolve per instrument."""
        a = session_minute(self._clock(self.p["entry_start"]))
        b = session_minute(self._clock(self.p["entry_end"]))
        return (bars.smin >= a) & (bars.smin < b)

    def _clock(self, v: str) -> str:
        return {"rth_start": self.instrument.rth_start, "rth_end": self.instrument.rth_end}.get(v, v)

    def _rth(self, bars: Bars) -> np.ndarray:
        a, b = session_minute(self.instrument.rth_start), session_minute(self.instrument.rth_end)
        return (bars.smin >= a) & (bars.smin < b)

    def _can_trade(self, i: int) -> bool:
        return self._day_trades.get(int(self.bars.day[i]), 0) < self.p["max_trades_per_day"]

    def _emit(self, i: int, sig: Signal) -> Signal:
        d = int(self.bars.day[i])
        self._day_trades[d] = self._day_trades.get(d, 0) + 1
        return sig

    # ---- interface
    def prepare(self, bars: Bars) -> None:
        self.bars = bars
        self._day_trades = {}
        self._prepare(bars)

    @abstractmethod
    def _prepare(self, bars: Bars) -> None: ...

    @abstractmethod
    def on_bar(self, i: int) -> Signal | None: ...

    def exit_signal(self, i: int, pos: dict) -> bool:
        return False

    def candidates(self) -> np.ndarray | None:
        return None

    def on_trade_closed(self, i: int, net_pnl: float) -> None:
        pass


# ------------------------------------------------------------------ indicator helpers (all causal)
def day_starts(day: np.ndarray) -> np.ndarray:
    """Index of the first bar of each bar's trading day."""
    first = np.r_[True, day[1:] != day[:-1]]
    idx = np.flatnonzero(first)
    return idx[np.cumsum(first) - 1]


def group_cumsum(x: np.ndarray, start_idx: np.ndarray) -> np.ndarray:
    """Cumulative sum that restarts at each group's first index (start_idx[i] = first index of i's group)."""
    cs = np.cumsum(x)
    base = np.where(start_idx > 0, cs[start_idx - 1], 0.0)
    return cs - base


def true_range(bars: Bars) -> np.ndarray:
    prev = np.r_[bars.close[0], bars.close[:-1]]
    return np.maximum(bars.high - bars.low, np.maximum(np.abs(bars.high - prev), np.abs(bars.low - prev)))


def rolling_mean(x: np.ndarray, n: int) -> np.ndarray:
    """Trailing mean over n bars; NaN until n bars exist."""
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        cs = np.cumsum(np.r_[0.0, x])
        out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def ema(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy()
