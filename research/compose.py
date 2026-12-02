"""Staged composition: a strategy = ENTRY SETUP + up to 2 CONTEXT FILTERS + EXIT TEMPLATE.

The menu (setups, filters, exits and their grids) is pre-registered in research/IDEA_BANK.md and built from
MENU below. Everything is causal: a value used on bar i is known at the close of bar i. Distances are in
units of ADR = the mean regular-session range of the previous 20 sessions, known before the session opens.

Daily risk rules (size, daily stop, daily profit cap, payout reserve) live in the prop simulator overlay
(sim/prop_sim.py), not here.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from research.backtest.bars import Bars, session_minute
from research.backtest.engine import Signal
from research.strategies.base import Strategy, day_starts, group_cumsum, register

ADR_WINDOW = 20
MIN_STOP_TICKS = 4


# ============================================================================ context (shared indicators)
class Ctx:
    """Causal per-bar arrays shared by setups and filters. Built once per Bars object."""

    def __init__(self, bars: Bars):
        inst = bars.instrument
        r0, r1 = session_minute(inst.rth_start), session_minute(inst.rth_end)
        self.bars, self.n = bars, len(bars)
        self.session_len = r1 - r0
        self.m = bars.smin - r0                               # minutes since the regular-session open
        self.rth = (self.m >= 0) & (self.m < self.session_len)
        o, h, l, c, v, day = bars.open, bars.high, bars.low, bars.close, bars.volume, bars.day
        ds = day_starts(day)
        udays = np.unique(day)
        di = np.searchsorted(udays, day)

        # ---- one row per session, from regular-session bars only
        r = pd.DataFrame({"day": day[self.rth], "o": o[self.rth], "h": h[self.rth], "l": l[self.rth], "c": c[self.rth]})
        g = r.groupby("day")
        d = pd.DataFrame({"open": g["o"].first(), "high": g["h"].max(), "low": g["l"].min(), "close": g["c"].last()})
        rng = d["high"] - d["low"]
        d["adr"] = rng.rolling(ADR_WINDOW, min_periods=10).mean().shift(1)
        d["prev_high"], d["prev_low"], d["prev_close"] = d["high"].shift(1), d["low"].shift(1), d["close"].shift(1)
        path = d["close"].diff().abs().rolling(5).sum()
        d["er5"] = ((d["close"] - d["close"].shift(5)).abs() / path.where(path > 0)).shift(1)
        d["sma20"] = d["close"].rolling(20).mean().shift(1)
        d["adr_med"] = d["adr"].rolling(250, min_periods=60).median()
        d = d.reindex(udays)

        def per_bar(col):
            return d[col].to_numpy(dtype=float)[di]
        self.adr = per_bar("adr")
        self.prev_high, self.prev_low, self.prev_close = per_bar("prev_high"), per_bar("prev_low"), per_bar("prev_close")
        self.er5, self.sma20, self.adr_med = per_bar("er5"), per_bar("sma20"), per_bar("adr_med")
        self.rth_open = np.where(self.rth, per_bar("open"), np.nan)      # only visible once the session is open
        self.dow = np.array([date.fromordinal(int(x)).weekday() for x in udays])[di]
        with np.errstate(invalid="ignore", divide="ignore"):
            self.close_loc = (self.prev_close - self.prev_low) / (self.prev_high - self.prev_low)
            self.gap = (self.rth_open - self.prev_close) / self.adr      # in ADR units

        # ---- running extremes inside the session (include the current bar)
        s = pd.DataFrame({"day": day, "hi": np.where(self.rth, h, -np.inf), "lo": np.where(self.rth, l, np.inf),
                          "ohi": np.where(self.m < 0, h, -np.inf), "olo": np.where(self.m < 0, l, np.inf)})
        gg = s.groupby("day")
        self.run_hi, self.run_lo = gg["hi"].cummax().to_numpy(), gg["lo"].cummin().to_numpy()
        on_hi, on_lo = gg["ohi"].cummax().to_numpy(), gg["olo"].cummin().to_numpy()
        ok = self.rth & np.isfinite(on_hi) & np.isfinite(on_lo)
        self.on_high, self.on_low = np.where(ok, on_hi, np.nan), np.where(ok, on_lo, np.nan)

        # ---- session VWAP and the spread of closes around it
        tp = (h + l + c) / 3.0
        vv = np.where(self.rth, np.maximum(v, 1.0), 0.0)
        cum_v, cum_pv = group_cumsum(vv, ds), group_cumsum(tp * vv, ds)
        with np.errstate(invalid="ignore", divide="ignore"):
            self.vwap = np.where(cum_v > 0, cum_pv / cum_v, np.nan)
            dev = np.where(self.rth, c - self.vwap, 0.0)
            cnt = group_cumsum(self.rth.astype(float), ds)
            sd = np.sqrt(np.where(cnt > 0, group_cumsum(dev * dev, ds) / np.maximum(cnt, 1), np.nan))
            self.vwap_z = np.where(sd > 0, (c - self.vwap) / sd, 0.0)
        self._ds, self._day = ds, day

    def session_value(self, at_minute: int, values: np.ndarray) -> np.ndarray:
        """`values` at session minute `at_minute`, visible on that bar and every later bar of the same day."""
        x = pd.Series(np.where(self.m == at_minute, values, np.nan))
        out = x.groupby(self._day).ffill().to_numpy()
        return np.where(self.m >= at_minute, out, np.nan)

    def opening_range(self, minutes: int) -> tuple[np.ndarray, np.ndarray]:
        b = self.bars
        inr = (self.m >= 0) & (self.m < minutes)
        s = pd.DataFrame({"day": b.day, "hi": np.where(inr, b.high, -np.inf), "lo": np.where(inr, b.low, np.inf)})
        g = s.groupby("day")
        hi, lo = g["hi"].cummax().to_numpy(), g["lo"].cummin().to_numpy()
        done = self.rth & (self.m >= minutes) & np.isfinite(hi) & np.isfinite(lo)
        return np.where(done, hi, np.nan), np.where(done, lo, np.nan)


_CTX: dict[int, Ctx] = {}


def get_ctx(bars: Bars) -> Ctx:
    key = id(bars)
    if key not in _CTX:
        if len(_CTX) > 8:
            _CTX.clear()
        _CTX[key] = Ctx(bars)
    c = _CTX[key]
    if c.bars is not bars:                 # id reuse after garbage collection
        c = _CTX[key] = Ctx(bars)
    return c


def _prev(x: np.ndarray) -> np.ndarray:
    return np.r_[x[0], x[:-1]]


def _cross_back(ctx: Ctx, level_hi, level_lo):
    """Failed break: a close beyond the level on the previous bar, a close back inside on this one."""
    c = ctx.bars.close
    pc, same = _prev(c), _prev(ctx.bars.day) == ctx.bars.day
    with np.errstate(invalid="ignore"):
        short = same & (pc > level_hi) & (c <= level_hi)
        long = same & (pc < level_lo) & (c >= level_lo)
    return long, short


# ============================================================================ entry setups
# each: f(ctx, params) -> (long, short) boolean arrays; the strategy adds the entry window and data checks
def s_orb(ctx, p):
    hi, lo = ctx.opening_range(p["range_min"])
    c = ctx.bars.close
    with np.errstate(invalid="ignore"):
        return c > hi, c < lo


def s_orb_fade(ctx, p):
    hi, lo = ctx.opening_range(p["range_min"])
    return _cross_back(ctx, hi, lo)


def s_vwap_rev(ctx, p):
    ok = ctx.m >= 30
    return ok & (ctx.vwap_z <= -p["z"]), ok & (ctx.vwap_z >= p["z"])


def s_vwap_pullback(ctx, p):
    b, t = ctx.bars, p["trend_min"]
    with np.errstate(invalid="ignore"):
        move = (ctx.session_value(t - 1, b.close) - ctx.rth_open) / ctx.adr
        long = (move >= 0.10) & (b.low <= ctx.vwap) & (b.close > ctx.vwap)
        short = (move <= -0.10) & (b.high >= ctx.vwap) & (b.close < ctx.vwap)
    return long, short


def s_gap_fade(ctx, p):
    first = ctx.m == 0
    with np.errstate(invalid="ignore"):
        return first & (ctx.gap <= -p["gap"]), first & (ctx.gap >= p["gap"])


def s_gap_go(ctx, p):
    long, short = s_gap_fade(ctx, p)
    return short, long


def _opened_inside(ctx):
    with np.errstate(invalid="ignore"):
        return (ctx.rth_open <= ctx.prev_high) & (ctx.rth_open >= ctx.prev_low)


def s_pdh_break(ctx, p):
    c, ok = ctx.bars.close, _opened_inside(ctx)
    with np.errstate(invalid="ignore"):
        return ok & (c > ctx.prev_high), ok & (c < ctx.prev_low)


def s_pdh_fade(ctx, p):
    long, short = _cross_back(ctx, ctx.prev_high, ctx.prev_low)
    return long & ctx.rth, short & ctx.rth


def s_on_break(ctx, p):
    c = ctx.bars.close
    with np.errstate(invalid="ignore"):
        return c > ctx.on_high, c < ctx.on_low


def s_on_fade(ctx, p):
    return _cross_back(ctx, ctx.on_high, ctx.on_low)


def s_tod_mom(ctx, p):
    """First 30 minutes (from the prior close) predicts the last stretch of the session."""
    first = ctx.session_value(29, ctx.bars.close) - ctx.prev_close
    at = ctx.m == ctx.session_len - p["last_min"]
    with np.errstate(invalid="ignore"):
        return at & (first > 0), at & (first < 0)


def s_nr_break(ctx, p):
    b, n = ctx.bars, p["box_min"]
    hi = pd.Series(b.high).rolling(n).max().shift(1).to_numpy()
    lo = pd.Series(b.low).rolling(n).min().shift(1).to_numpy()
    with np.errstate(invalid="ignore"):
        tight = (ctx.m >= n) & ((hi - lo) <= p["k"] * ctx.adr)
        return tight & (b.close > hi), tight & (b.close < lo)


def s_extreme_fade(ctx, p):
    with np.errstate(invalid="ignore"):
        x = (ctx.bars.close - ctx.rth_open) / ctx.adr
        return x <= -p["k"], x >= p["k"]


def s_ts_mom(ctx, p):
    c, n = ctx.bars.close, p["look_min"]
    past = np.r_[np.full(n, np.nan), c[:-n]]
    with np.errstate(invalid="ignore"):
        x = np.where(ctx.m >= n, (c - past) / ctx.adr, np.nan)
        return x >= p["k"], x <= -p["k"]


def s_open_drive(ctx, p):
    at = ctx.m == 4
    with np.errstate(invalid="ignore"):
        x = (ctx.bars.close - ctx.rth_open) / ctx.adr
        return at & (x >= p["k"]), at & (x <= -p["k"])


def s_vp_div(ctx, p):
    """New session extreme made on fading volume: fade it."""
    b = ctx.bars
    v15 = pd.Series(b.volume).rolling(15).mean().to_numpy()
    v60 = pd.Series(b.volume).rolling(60).mean().to_numpy()
    with np.errstate(invalid="ignore"):
        weak = (ctx.m >= 60) & (v15 < p["vol_ratio"] * v60)
        return weak & (b.low <= ctx.run_lo), weak & (b.high >= ctx.run_hi)


def s_climax_fade(ctx, p):
    """A bar with a volume spike and an outsized range: fade the direction of that bar."""
    b = ctx.bars
    v30 = pd.Series(b.volume).rolling(30).mean().shift(1).to_numpy()
    r30 = pd.Series(b.high - b.low).rolling(30).mean().shift(1).to_numpy()
    with np.errstate(invalid="ignore"):
        spike = (ctx.m >= 30) & (b.volume >= p["k"] * v30) & ((b.high - b.low) >= 2.0 * r30)
        return spike & (b.close < b.open), spike & (b.close > b.open)


def s_clv_pressure(ctx, p):
    """Volume-weighted close location over a window turns clearly one-sided: go with the pressure."""
    b, n = ctx.bars, p["win"]
    rng = np.maximum(b.high - b.low, 1e-12)
    clv = ((b.close - b.low) - (b.high - b.close)) / rng
    num = pd.Series(clv * b.volume).rolling(n).sum().to_numpy()
    den = pd.Series(b.volume.astype(float)).rolling(n).sum().to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        x = np.where((ctx.m >= n) & (den > 0), num / den, np.nan)
        px = _prev(x)
        return (x >= 0.25) & (px < 0.25), (x <= -0.25) & (px > -0.25)


def s_persist(ctx, p):
    """Several 5-minute changes in a row with the same sign: follow the run."""
    c, n = ctx.bars.close, p["n"]
    up = np.ones(ctx.n, bool)
    dn = np.ones(ctx.n, bool)
    for k in range(n):
        a = np.r_[np.full(5 * k, np.nan), c[:ctx.n - 5 * k]] if k else c
        b_ = np.r_[np.full(5 * (k + 1), np.nan), c[:ctx.n - 5 * (k + 1)]]
        with np.errstate(invalid="ignore"):
            up &= (a - b_) > 0
            dn &= (a - b_) < 0
    at = (ctx.m >= 5 * n) & (ctx.m % 5 == 4)
    return at & up, at & dn


# ============================================================================ context filters
# each: f(ctx, params) -> (allow_long, allow_short) boolean arrays
def _both(x):
    return x, x


def f_regime(ctx, p):
    with np.errstate(invalid="ignore"):
        return _both((ctx.er5 >= 0.4) if p["state"] == "trend" else (ctx.er5 < 0.4))


def f_vol(ctx, p):
    with np.errstate(invalid="ignore"):
        return _both((ctx.adr > ctx.adr_med) if p["state"] == "high" else (ctx.adr <= ctx.adr_med))


def f_tod(ctx, p):
    a, b = {"morning": (0, 120), "midday": (120, 270), "afternoon": (270, 10 ** 6)}[p["state"]]
    return _both((ctx.m >= a) & (ctx.m < b))


def f_dow(ctx, p):
    return _both(ctx.dow != {"skip_mon": 0, "skip_fri": 4}[p["state"]])


def f_close_loc(ctx, p):
    with np.errstate(invalid="ignore"):
        top, bottom = ctx.close_loc > 2 / 3, ctx.close_loc < 1 / 3
    return (top, bottom) if p["state"] == "with" else (bottom, top)


def f_gap(ctx, p):
    with np.errstate(invalid="ignore"):
        small = np.abs(ctx.gap) < 0.25
        return _both(small if p["state"] == "small" else (np.abs(ctx.gap) >= 0.25))


def f_daily_trend(ctx, p):
    with np.errstate(invalid="ignore"):
        up, down = ctx.prev_close > ctx.sma20, ctx.prev_close < ctx.sma20
    return (up, down) if p["state"] == "with" else (down, up)


def f_on_range(ctx, p):
    with np.errstate(invalid="ignore"):
        big = (ctx.on_high - ctx.on_low) >= 0.5 * ctx.adr
        return _both(big if p["state"] == "large" else ~big & np.isfinite(ctx.on_high))


SETUPS = {"orb": s_orb, "orb_fade": s_orb_fade, "vwap_rev": s_vwap_rev, "vwap_pullback": s_vwap_pullback,
          "gap_fade": s_gap_fade, "gap_go": s_gap_go, "pdh_break": s_pdh_break, "pdh_fade": s_pdh_fade,
          "on_break": s_on_break, "on_fade": s_on_fade, "tod_mom": s_tod_mom, "nr_break": s_nr_break,
          "extreme_fade": s_extreme_fade, "ts_mom": s_ts_mom, "open_drive": s_open_drive, "vp_div": s_vp_div,
          "climax_fade": s_climax_fade, "clv_pressure": s_clv_pressure, "persist": s_persist}
FILTERS = {"regime": f_regime, "vol": f_vol, "tod": f_tod, "dow": f_dow, "close_loc": f_close_loc, "gap": f_gap,
           "daily_trend": f_daily_trend, "on_range": f_on_range}

# ---------------------------------------------------------------------------- the pre-registered menu
# setup -> (parameter variants, max trades per day). research/IDEA_BANK.md is generated from this.
MENU_SETUPS = {
    "orb": ([{"range_min": 5}, {"range_min": 15}, {"range_min": 30}, {"range_min": 60}], 1),
    "orb_fade": ([{"range_min": 15}, {"range_min": 30}], 1),
    "vwap_rev": ([{"z": 2.0}, {"z": 2.5}], 2),
    "vwap_pullback": ([{"trend_min": 60}, {"trend_min": 90}], 1),
    "gap_fade": ([{"gap": 0.25}, {"gap": 0.5}], 1),
    "gap_go": ([{"gap": 0.25}, {"gap": 0.5}], 1),
    "pdh_break": ([{}], 1),
    "pdh_fade": ([{}], 1),
    "on_break": ([{}], 1),
    "on_fade": ([{}], 1),
    "tod_mom": ([{"last_min": 60}, {"last_min": 30}], 1),
    "nr_break": ([{"box_min": 30, "k": 0.12}, {"box_min": 60, "k": 0.18}], 1),
    "extreme_fade": ([{"k": 0.75}, {"k": 1.0}], 1),
    "ts_mom": ([{"look_min": 30, "k": 0.3}, {"look_min": 60, "k": 0.3}], 2),
    "open_drive": ([{"k": 0.08}, {"k": 0.12}], 1),
    "vp_div": ([{"vol_ratio": 0.8}], 1),
    "climax_fade": ([{"k": 3.0}, {"k": 4.0}], 2),
    "clv_pressure": ([{"win": 20}, {"win": 60}], 2),
    "persist": ([{"n": 5}], 2),
}
MENU_FILTERS = [("regime", "trend"), ("regime", "chop"), ("vol", "high"), ("vol", "low"), ("tod", "morning"),
                ("tod", "midday"), ("tod", "afternoon"), ("dow", "skip_mon"), ("dow", "skip_fri"),
                ("close_loc", "with"), ("close_loc", "against"), ("gap", "small"), ("gap", "large"),
                ("daily_trend", "with"), ("daily_trend", "against"), ("on_range", "large"), ("on_range", "small")]
STAGE_A_EXIT = {"kind": "bracket", "stop": 0.25, "rr": 1.0}
MENU_EXITS = (
    [{"kind": "bracket", "stop": s, "rr": rr} for s in (0.15, 0.25, 0.35) for rr in (1.0, 1.5, 2.0)]
    + [{"kind": "trail", "stop": s} for s in (0.2, 0.3)]
    + [{"kind": "time", "stop": 0.25, "hold_min": hm} for hm in (30, 60, 120)]
    + [{"kind": "session", "stop": s} for s in (0.25, 0.35)]
)


def spec(setup: str, setup_params: dict, filters=(), exit_=None, delay_bars: int = 0) -> dict:
    """Parameter dict for the `composed` strategy."""
    if setup not in MENU_SETUPS:
        raise KeyError(setup)
    if len(filters) > 2:
        raise ValueError("at most 2 context filters per strategy")
    return {"qty": 1, "entry_start": "rth_start", "entry_end": "rth_end", "max_trades_per_day": MENU_SETUPS[setup][1],
            "setup": setup, "setup_params": dict(setup_params), "filters": [list(f) for f in filters],
            "exit": dict(exit_ or STAGE_A_EXIT), "delay_bars": int(delay_bars)}


def label(p: dict) -> str:
    sp = ",".join(f"{k}={v}" for k, v in p["setup_params"].items())
    fl = "+".join(f"{a}:{b}" for a, b in p["filters"]) or "none"
    ex = ",".join(f"{k}={v}" for k, v in p["exit"].items())
    return f"{p['setup']}({sp}) | filters {fl} | exit {ex}"


@register
class Composed(Strategy):
    name = "composed"
    PARAMS = ("setup", "setup_params", "filters", "exit", "delay_bars")
    LAST_ENTRY_BEFORE_CLOSE_MIN = 20

    def _prepare(self, bars: Bars) -> None:
        p, ctx = self.p, get_ctx(bars)
        long, short = SETUPS[p["setup"]](ctx, p["setup_params"])
        for name, state in p["filters"]:
            al, as_ = FILTERS[name](ctx, {"state": state})
            long, short = long & al, short & as_
        ok = ctx.rth & (ctx.m < ctx.session_len - self.LAST_ENTRY_BEFORE_CLOSE_MIN) & np.isfinite(ctx.adr) & (ctx.adr > 0)
        long, short = np.asarray(long, bool) & ok, np.asarray(short, bool) & ok
        k = p["delay_bars"]
        if k:                                   # stress test: act k bars late (same day only)
            same = np.r_[np.zeros(k, bool), bars.day[k:] == bars.day[:-k]]
            long = np.r_[np.zeros(k, bool), long[:-k]] & same & ok
            short = np.r_[np.zeros(k, bool), short[:-k]] & same & ok
        short &= ~long
        self.long_sig, self.short_sig, self.adr = long, short, ctx.adr
        self._cand = np.flatnonzero(long | short)

    def candidates(self):
        return self._cand

    def on_bar(self, i: int):
        if not (self.long_sig[i] or self.short_sig[i]) or not self._can_trade(i):
            return None
        ex, tick = self.p["exit"], self.instrument.tick_size
        stop_ticks = max(float(round(ex["stop"] * self.adr[i] / tick)), MIN_STOP_TICKS)
        target = stop_ticks * ex["rr"] if ex["kind"] == "bracket" else None
        hold = int(ex["hold_min"] // self.bars.bar_minutes) if ex["kind"] == "time" else None
        return self._emit(i, Signal(side=1 if self.long_sig[i] else -1, qty=self.p["qty"], stop_ticks=stop_ticks,
                                    target_ticks=target, max_hold_bars=hold, tag=self.p["setup"]))

    def exit_signal(self, i: int, pos: dict) -> bool:
        if self.p["exit"]["kind"] == "trail":
            # once the trade is one initial-risk ahead at a bar close, trail the stop one initial-risk behind the close
            risk = pos.setdefault("_risk", abs(pos["entry"] - pos["stop"]))
            c, side = self.bars.close[i], pos["side"]
            if (c - pos["entry"]) * side >= risk:
                new = self.instrument.round_to_tick(c - side * risk)
                if (new - pos["stop"]) * side > 0:
                    pos["stop"] = new
        return False


@register
class Replay(Strategy):
    """Fires at fixed bar indices with fixed sides. Used for the matched random-direction baseline."""
    name = "replay"
    PARAMS = ("bars_idx", "sides", "exit")

    def _prepare(self, bars: Bars) -> None:
        self._cand = np.asarray(self.p["bars_idx"], dtype=np.int64)
        self._side = dict(zip(self._cand.tolist(), self.p["sides"]))
        self.adr = get_ctx(bars).adr

    def candidates(self):
        return self._cand

    def on_bar(self, i: int):
        s = self._side.get(i)
        if s is None or not self._can_trade(i):
            return None
        ex, tick = self.p["exit"], self.instrument.tick_size
        stop_ticks = max(float(round(ex["stop"] * self.adr[i] / tick)), MIN_STOP_TICKS)
        return self._emit(i, Signal(side=int(s), qty=self.p["qty"], stop_ticks=stop_ticks,
                                    target_ticks=stop_ticks * ex["rr"], tag="replay"))
