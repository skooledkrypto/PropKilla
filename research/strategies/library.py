"""Baseline strategies. TEST SUBJECTS for the pipeline, NOT recommendations.

Every parameter comes from config/strategies.yaml. None of these was tuned, and none is copied from a
reference repo.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from research.backtest.bars import Bars, session_minute
from research.backtest.engine import Signal
from research.strategies.base import (Strategy, day_starts, ema, group_cumsum, register, rolling_mean,
                                      true_range)


@register
class OpeningRangeBreakout(Strategy):
    """Enter on the first close outside the opening range; stop at the far side of the range (capped)."""
    name = "orb"
    PARAMS = ("range_minutes", "breakout_buffer_ticks", "max_stop_ticks", "min_stop_ticks", "reward_risk")

    def _prepare(self, bars: Bars) -> None:
        p, tick = self.p, self.instrument.tick_size
        rth0 = session_minute(self.instrument.rth_start)
        in_range = (bars.smin >= rth0) & (bars.smin < rth0 + p["range_minutes"])
        s = pd.DataFrame({"day": bars.day, "h": np.where(in_range, bars.high, -np.inf),
                          "l": np.where(in_range, bars.low, np.inf)})
        g = s.groupby("day")
        hi, lo = g["h"].cummax().to_numpy(), g["l"].cummin().to_numpy()   # causal running extremes
        self.rng_hi = np.where(np.isfinite(hi), hi, np.nan)
        self.rng_lo = np.where(np.isfinite(lo), lo, np.nan)
        after = (bars.smin >= rth0 + p["range_minutes"]) & self._window(bars)
        buf = p["breakout_buffer_ticks"] * tick
        self.long_sig = after & (bars.close > self.rng_hi + buf)
        self.short_sig = after & (bars.close < self.rng_lo - buf)
        self._cand = np.flatnonzero(self.long_sig | self.short_sig)

    def candidates(self):
        return self._cand

    def on_bar(self, i: int):
        if not (self.long_sig[i] or self.short_sig[i]) or not self._can_trade(i):
            return None
        p, tick = self.p, self.instrument.tick_size
        side = 1 if self.long_sig[i] else -1
        far = self.rng_lo[i] if side > 0 else self.rng_hi[i]
        stop_ticks = abs(self.bars.close[i] - far) / tick
        stop_ticks = float(min(max(stop_ticks, p["min_stop_ticks"]), p["max_stop_ticks"]))
        return self._emit(i, Signal(side=side, qty=p["qty"], stop_ticks=stop_ticks,
                                    target_ticks=stop_ticks * p["reward_risk"], tag="orb"))


@register
class VwapReversion(Strategy):
    """Fade stretches away from the RTH-anchored VWAP; target the VWAP, stop a multiple of the band beyond."""
    name = "vwap_reversion"
    PARAMS = ("entry_z", "stop_z", "warmup_minutes", "min_stop_ticks", "max_stop_ticks")

    def _prepare(self, bars: Bars) -> None:
        p = self.p
        rth = self._rth(bars)
        tp = (bars.high + bars.low + bars.close) / 3.0
        v = np.where(rth, np.maximum(bars.volume, 1.0), 0.0)
        ds = day_starts(bars.day)
        cum_v = group_cumsum(v, ds)
        cum_pv = group_cumsum(tp * v, ds)
        with np.errstate(invalid="ignore", divide="ignore"):
            self.vwap = np.where(cum_v > 0, cum_pv / cum_v, np.nan)
            dev = np.where(rth, bars.close - self.vwap, 0.0)
            cnt = group_cumsum(rth.astype(float), ds)
            self.sd = np.sqrt(np.where(cnt > 0, group_cumsum(dev * dev, ds) / np.maximum(cnt, 1), np.nan))
            self.z = np.where(self.sd > 0, (bars.close - self.vwap) / self.sd, 0.0)
        rth0 = session_minute(self.instrument.rth_start)
        ok = self._window(bars) & (bars.smin >= rth0 + p["warmup_minutes"]) & np.isfinite(self.z)
        self.long_sig = ok & (self.z <= -p["entry_z"])
        self.short_sig = ok & (self.z >= p["entry_z"])
        self._cand = np.flatnonzero(self.long_sig | self.short_sig)

    def candidates(self):
        return self._cand

    def on_bar(self, i: int):
        if not (self.long_sig[i] or self.short_sig[i]) or not self._can_trade(i):
            return None
        p, tick = self.p, self.instrument.tick_size
        side = 1 if self.long_sig[i] else -1
        stop_ticks = float(min(max(p["stop_z"] * self.sd[i] / tick, p["min_stop_ticks"]), p["max_stop_ticks"]))
        return self._emit(i, Signal(side=side, qty=p["qty"], stop_ticks=stop_ticks,
                                    target_price=float(self.vwap[i]), tag="vwap"))


@register
class TrendRegime(Strategy):
    """EMA cross in the direction of the trend, only when the efficiency-ratio regime filter says 'trending'."""
    name = "trend_regime"
    PARAMS = ("fast", "slow", "er_window", "er_min", "atr_window", "stop_atr", "reward_risk",
              "min_stop_ticks", "max_stop_ticks")

    def _prepare(self, bars: Bars) -> None:
        p = self.p
        c = bars.close
        self.fast, self.slow = ema(c, p["fast"]), ema(c, p["slow"])
        diff = self.fast - self.slow
        prev = np.r_[0.0, diff[:-1]]
        n = p["er_window"]
        net = np.abs(c - np.r_[np.full(n, np.nan), c[:-n]]) if len(c) > n else np.full(len(c), np.nan)
        path = rolling_mean(np.abs(np.r_[0.0, np.diff(c)]), n) * n
        with np.errstate(invalid="ignore", divide="ignore"):
            self.er = np.where(path > 0, net / path, 0.0)
        self.atr = rolling_mean(true_range(bars), p["atr_window"])
        warm = np.arange(len(c)) >= max(p["slow"] * 3, n, p["atr_window"])
        ok = self._window(bars) & warm & (self.er >= p["er_min"]) & np.isfinite(self.atr)
        self.long_sig = ok & (diff > 0) & (prev <= 0)
        self.short_sig = ok & (diff < 0) & (prev >= 0)
        self.diff = diff
        self._cand = np.flatnonzero(self.long_sig | self.short_sig)

    def candidates(self):
        return self._cand

    def on_bar(self, i: int):
        if not (self.long_sig[i] or self.short_sig[i]) or not self._can_trade(i):
            return None
        p, tick = self.p, self.instrument.tick_size
        side = 1 if self.long_sig[i] else -1
        stop_ticks = float(min(max(p["stop_atr"] * self.atr[i] / tick, p["min_stop_ticks"]), p["max_stop_ticks"]))
        return self._emit(i, Signal(side=side, qty=p["qty"], stop_ticks=stop_ticks,
                                    target_ticks=stop_ticks * p["reward_risk"], tag="trend"))

    def exit_signal(self, i: int, pos: dict) -> bool:
        return self.diff[i] * pos["side"] < 0   # cross back against the position


@register
class RandomEntry(Strategy):
    """ZERO-EDGE BASELINE: random time, random direction, symmetric bracket. Expectation is minus costs."""
    name = "random_entry"
    PARAMS = ("trades_per_day", "stop_ticks", "target_ticks", "seed")

    def _prepare(self, bars: Bars) -> None:
        p = self.p
        win = self._window(bars)
        self.fire = np.zeros(len(bars), dtype=bool)
        self.side = np.ones(len(bars), dtype=np.int64)
        # one RNG per trading day, so a day's entries do not depend on how much other data is loaded
        bounds = np.flatnonzero(np.r_[True, bars.day[1:] != bars.day[:-1], True])
        for a, b in zip(bounds[:-1], bounds[1:]):
            rng = np.random.default_rng([int(p["seed"]), int(bars.day[a])])
            n_win = int(win[a:b].sum())
            if n_win == 0:
                continue
            u, v = rng.random(b - a), rng.random(b - a)
            self.fire[a:b] = win[a:b] & (u < p["trades_per_day"] / n_win)
            self.side[a:b] = np.where(v < 0.5, 1, -1)
        self._cand = np.flatnonzero(self.fire)

    def candidates(self):
        return self._cand

    def on_bar(self, i: int):
        if not self.fire[i] or not self._can_trade(i):
            return None
        p = self.p
        return self._emit(i, Signal(side=int(self.side[i]), qty=p["qty"], stop_ticks=p["stop_ticks"],
                                    target_ticks=p["target_ticks"], tag="random"))
