"""Synthetic 1-minute futures bars so the whole pipeline can be tested without market data.

The default generator has NO EDGE by construction (driftless random walk with volatility clustering and an
intraday volatility profile). Any strategy that looks profitable on it is noise: that is the point, it lets
us check that the validation suite refuses to be fooled.

`open_drive` injects a deliberate, artificial edge (the first minutes of RTH predict the next stretch) and is
used only by tests to prove the pipeline can detect an edge when one really exists.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from config.loader import Instrument
from data import calendar as cal

SUBSTEPS = 4  # 15-second steps aggregated into 1-minute OHLC


@dataclass(frozen=True)
class SyntheticSpec:
    start_price: float = 20000.0
    annual_vol: float = 0.20          # annualised volatility of log returns
    vol_of_vol: float = 0.25          # daily log-vol AR(1) innovation size
    vol_persistence: float = 0.95
    rth_vol_multiplier: float = 3.0   # RTH minutes are this many times more volatile than overnight
    open_close_bump: float = 1.8      # extra volatility in the first/last 30 minutes of RTH
    base_volume: float = 200.0
    open_drive: float = 0.0           # 0 = no edge. >0 injects drift after the RTH open (TEST ONLY)
    open_drive_lookback_min: int = 15
    open_drive_duration_min: int = 120


DEFAULT_START_PRICES = {"MNQ": 20000.0, "MES": 5500.0, "MYM": 42000.0, "M2K": 2200.0, "MGC": 2600.0, "MCL": 70.0}


def generate_bars(
    instrument: Instrument,
    start: date,
    n_days: int,
    seed: int = 0,
    spec: SyntheticSpec | None = None,
) -> pd.DataFrame:
    """Return 1-minute OHLCV bars (UTC index, bar timestamp = bar open) for n_days trading days."""
    spec = spec or SyntheticSpec(start_price=DEFAULT_START_PRICES.get(instrument.symbol, 1000.0))
    rng = np.random.default_rng(seed)
    days, d = [], start
    while len(days) < n_days:
        if cal.is_trading_day(d):
            days.append(d)
        d += timedelta(days=1)

    rth_start = cal.hhmm_to_minute(instrument.rth_start)
    rth_end = cal.hhmm_to_minute(instrument.rth_end)
    minute_sigma_base = spec.annual_vol / np.sqrt(252.0)  # per trading day; split across minutes below

    frames = []
    log_price = np.log(spec.start_price)
    log_vol = 0.0
    for day in days:
        open_utc, close_utc = cal.session_bounds(day)
        n = int((close_utc - open_utc).total_seconds() // 60)
        idx = pd.date_range(open_utc, periods=n, freq="1min", tz="UTC")
        mod = cal.minute_of_day_ct(idx)
        in_rth = (mod >= rth_start) & (mod < rth_end)
        w = np.where(in_rth, spec.rth_vol_multiplier, 1.0)
        edge = in_rth & ((mod < rth_start + 30) | (mod >= rth_end - 30))
        w = np.where(edge, w * spec.open_close_bump, w)
        w = w / np.sqrt(np.sum(w ** 2))  # day variance sums to 1 before the daily vol factor

        log_vol = spec.vol_persistence * log_vol + spec.vol_of_vol * rng.standard_normal()
        day_sigma = minute_sigma_base * np.exp(log_vol - 0.5 * spec.vol_of_vol ** 2 / (1 - spec.vol_persistence ** 2))
        sig = np.repeat(w * day_sigma / np.sqrt(SUBSTEPS), SUBSTEPS)
        steps = rng.standard_normal(n * SUBSTEPS) * sig

        if spec.open_drive > 0:
            rth_idx = np.flatnonzero(in_rth)
            if len(rth_idx) > spec.open_drive_lookback_min + 5:
                a = rth_idx[0] * SUBSTEPS
                b = (rth_idx[0] + spec.open_drive_lookback_min) * SUBSTEPS
                c = min((rth_idx[0] + spec.open_drive_lookback_min + spec.open_drive_duration_min) * SUBSTEPS,
                        (rth_idx[-1] + 1) * SUBSTEPS)
                direction = np.sign(steps[a:b].sum())
                steps[b:c] += direction * spec.open_drive * sig[b:c]

        path = log_price + np.cumsum(steps)
        prices = np.exp(path).reshape(n, SUBSTEPS)
        prev_close = np.exp(log_price)
        opens = np.concatenate(([prev_close], prices[:-1, -1]))
        closes = prices[:, -1]
        highs = np.maximum(prices.max(axis=1), opens)
        lows = np.minimum(prices.min(axis=1), opens)
        vol = rng.poisson(spec.base_volume * (w / w.mean()) ** 2 + 1).astype(np.int64)
        log_price = path[-1]

        ts = instrument.tick_size
        frames.append(pd.DataFrame({
            "open": np.round(opens / ts) * ts,
            "high": np.round(highs / ts) * ts,
            "low": np.round(lows / ts) * ts,
            "close": np.round(closes / ts) * ts,
            "volume": vol,
        }, index=idx))
    df = pd.concat(frames)
    df["high"] = df[["open", "high", "low", "close"]].max(axis=1)
    df["low"] = df[["open", "high", "low", "close"]].min(axis=1)
    df.index.name = "ts"
    return df


def resample_bars(df: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """Aggregate 1-minute bars to N-minute bars (bar timestamp = bar open, bars never span sessions)."""
    if minutes == 1:
        return df
    days = cal.trading_day_ordinals(df.index)
    grp = [days, df.index.floor(f"{minutes}min")]
    out = df.groupby(grp).agg(open=("open", "first"), high=("high", "max"), low=("low", "min"),
                              close=("close", "last"), volume=("volume", "sum"))
    out.index = out.index.get_level_values(1)
    out.index.name = "ts"
    return out
