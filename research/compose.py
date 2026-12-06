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
        # distribution days (claude-trading-skills, market-top-detector): close down 0.2% or more on higher
        # regular-session volume than the day before; counted over the previous 25 sessions
        vol_d = pd.Series(v[self.rth]).groupby(day[self.rth]).sum().reindex(d.index)
        dist = ((d["close"] / d["close"].shift(1) - 1.0) <= -0.002) & (vol_d > vol_d.shift(1))
        d["dist25"] = dist.astype(float).rolling(25, min_periods=25).sum().shift(1)
        d = d.reindex(udays)

        def per_bar(col):
            return d[col].to_numpy(dtype=float)[di]
        self.adr = per_bar("adr")
        self.prev_high, self.prev_low, self.prev_close = per_bar("prev_high"), per_bar("prev_low"), per_bar("prev_close")
        self.er5, self.sma20, self.adr_med = per_bar("er5"), per_bar("sma20"), per_bar("adr_med")
        self.dist25 = per_bar("dist25")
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


def _lag(x: np.ndarray, k: int) -> np.ndarray:
    return np.r_[np.full(k, np.nan), x[:-k]] if k else x


def _bars5(ctx):
    """Trailing 5-minute bar ending on each 1-minute bar: (open, high, low, close, volume). Used at m % 5 == 4."""
    b = ctx.bars
    return (_lag(b.open, 4), pd.Series(b.high).rolling(5).max().to_numpy(), pd.Series(b.low).rolling(5).min().to_numpy(),
            b.close, pd.Series(b.volume).rolling(5).sum().to_numpy())


def s_orb_vol(ctx, p):
    """day-trader-skill scanner: 15-minute opening range, first close outside it, on a bar whose volume is at
    least `vol_x` times the average volume of the range bars."""
    hi, lo = ctx.opening_range(15)
    b = ctx.bars
    in_or = (ctx.m >= 0) & (ctx.m < 15)
    or_vol = ctx.session_value(14, group_cumsum(np.where(in_or, b.volume, 0.0), ctx._ds)) / 15.0
    with np.errstate(invalid="ignore"):
        ok = b.volume >= p["vol_x"] * or_vol
        return ok & (b.close > hi), ok & (b.close < lo)


def s_rsi_rev(ctx, p):
    """gtja191 #63: RSI over the last `n` five-minute changes; fade the extremes."""
    c, n = ctx.bars.close, p["n"]
    up, tot = np.zeros(ctx.n), np.zeros(ctx.n)
    for k in range(n):
        d = _lag(c, 5 * k) - _lag(c, 5 * (k + 1))
        up, tot = up + np.maximum(d, 0.0), tot + np.abs(d)
    with np.errstate(invalid="ignore", divide="ignore"):
        rsi = np.where(tot > 0, 100.0 * up / tot, np.nan)
        at = (ctx.m >= 5 * n) & (ctx.m % 5 == 4)
        return at & (rsi <= p["lo"]), at & (rsi >= 100 - p["lo"])


def s_boll_fade(ctx, p):
    """gtja191 #4 (band branches): the mean of the last 2 five-minute closes is `k` standard deviations
    outside the mean of the last 8; fade it."""
    c = ctx.bars.close
    cs = np.vstack([_lag(c, 5 * k) for k in range(8)])
    m8, sd8, m2 = cs.mean(axis=0), cs.std(axis=0), (cs[0] + cs[1]) / 2.0
    at = (ctx.m >= 40) & (ctx.m % 5 == 4)
    with np.errstate(invalid="ignore"):
        return at & (m2 < m8 - p["k"] * sd8), at & (m2 > m8 + p["k"] * sd8)


def s_wick_reject(ctx, p):
    """qlib158 KLOW2 / KUP2: a 5-minute bar that makes a `n`-bar (5-minute) extreme on above-average volume and
    closes with a long rejection wick; trade away from the wick."""
    o5, h5, l5, c5, v5 = _bars5(ctx)
    n, b = p["n"], ctx.bars
    lo_n = pd.Series(b.low).rolling(5 * n).min().to_numpy()
    hi_n = pd.Series(b.high).rolling(5 * n).max().to_numpy()
    v_avg = pd.Series(b.volume).rolling(100).mean().to_numpy() * 5.0
    with np.errstate(invalid="ignore", divide="ignore"):
        rng = h5 - l5
        low_wick = np.where(rng > 0, (np.minimum(o5, c5) - l5) / rng, 0.0)
        up_wick = np.where(rng > 0, (h5 - np.maximum(o5, c5)) / rng, 0.0)
        at = (ctx.m >= 5 * n) & (ctx.m % 5 == 4) & (v5 > v_avg)
        return at & (l5 <= lo_n) & (low_wick >= p["wick"]), at & (h5 >= hi_n) & (up_wick >= p["wick"])


def s_burst_go(ctx, p):
    """gtja191 #188: a 5-minute bar whose range is `k` times the average of the previous 11, closing in its
    outer 20%; go with the bar. (The mirror of the volume climax fade.)"""
    o5, h5, l5, c5, v5 = _bars5(ctx)
    rng = h5 - l5
    avg = np.vstack([_lag(rng, 5 * k) for k in range(1, 12)]).mean(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        loc = np.where(rng > 0, (c5 - l5) / rng, 0.5)
        at = (ctx.m >= 60) & (ctx.m % 5 == 4) & (rng >= p["k"] * avg)
        return at & (loc >= 0.8), at & (loc <= 0.2)


def s_vol_surge_rev(ctx, p):
    """alpha101 #7 / gtja191 #85: on a bar with above-average volume, fade a 7-minute move that is large
    compared with the last 60 minutes."""
    b = ctx.bars
    d7 = b.close - _lag(b.close, 7)
    rank = pd.Series(np.abs(d7)).rolling(60).rank(pct=True).to_numpy()
    v20 = pd.Series(b.volume).rolling(20).mean().shift(1).to_numpy()
    with np.errstate(invalid="ignore"):
        at = (ctx.m >= 67) & (b.volume > v20) & (rank >= p["rank"])
        return at & (d7 < 0), at & (d7 > 0)


def s_aroon(ctx, p):
    """gtja191 #133: Aroon oscillator over `n` minutes (which is fresher, the recent high or the recent low)
    crossing +50 / -50; go with it."""
    b, n = ctx.bars, p["n"]
    hi_pos = pd.Series(b.high).rolling(n).apply(np.argmax, raw=True).to_numpy()
    lo_pos = pd.Series(b.low).rolling(n).apply(np.argmin, raw=True).to_numpy()
    osc = 100.0 * (hi_pos - lo_pos) / n
    posc = _prev(osc)
    with np.errstate(invalid="ignore"):
        at = ctx.m >= n
        return at & (osc >= 50) & (posc < 50), at & (osc <= -50) & (posc > -50)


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


def f_distribution(ctx, p):
    """claude-trading-skills market-top-detector: number of distribution days in the previous 25 sessions."""
    with np.errstate(invalid="ignore"):
        return _both((ctx.dist25 >= 4) if p["state"] == "heavy" else (ctx.dist25 < 4))


# Breadth proxy built from our own data: the session move (close minus regular-session open) of each index
# micro, per timestamp. Filled by the funnel from research data only (never the holdout). symbol -> pd.Series.
CROSS: dict[str, pd.Series] = {}
INDEX_AGREE_MIN = 3


def f_index_agree(ctx, p):
    """Longs only while at least 3 of the index micros (MES, MNQ, MYM, M2K) trade above their own session
    open on the same minute, shorts only while at least 3 trade below; `against` is the reverse."""
    ups, dns = np.zeros(ctx.n, int), np.zeros(ctx.n, int)
    for s in CROSS.values():
        x = s.reindex(ctx.bars.index).to_numpy(dtype=float)
        with np.errstate(invalid="ignore"):
            ups, dns = ups + (x > 0), dns + (x < 0)
    up, dn = ups >= INDEX_AGREE_MIN, dns >= INDEX_AGREE_MIN
    return (up, dn) if p["state"] == "with" else (dn, up)


def session_move(bars: Bars) -> pd.Series:
    """Input for CROSS: close minus the regular-session open, NaN outside the regular session."""
    ctx = get_ctx(bars)
    return pd.Series(np.where(ctx.rth, bars.close - ctx.rth_open, np.nan), index=bars.index)


SETUPS = {"orb": s_orb, "orb_fade": s_orb_fade, "vwap_rev": s_vwap_rev, "vwap_pullback": s_vwap_pullback,
          "gap_fade": s_gap_fade, "gap_go": s_gap_go, "pdh_break": s_pdh_break, "pdh_fade": s_pdh_fade,
          "on_break": s_on_break, "on_fade": s_on_fade, "tod_mom": s_tod_mom, "nr_break": s_nr_break,
          "extreme_fade": s_extreme_fade, "ts_mom": s_ts_mom, "open_drive": s_open_drive, "vp_div": s_vp_div,
          "climax_fade": s_climax_fade, "clv_pressure": s_clv_pressure, "persist": s_persist,
          "orb_vol": s_orb_vol, "rsi_rev": s_rsi_rev, "boll_fade": s_boll_fade, "wick_reject": s_wick_reject,
          "burst_go": s_burst_go, "vol_surge_rev": s_vol_surge_rev, "aroon": s_aroon}
FILTERS = {"regime": f_regime, "vol": f_vol, "tod": f_tod, "dow": f_dow, "close_loc": f_close_loc, "gap": f_gap,
           "daily_trend": f_daily_trend, "on_range": f_on_range, "distribution": f_distribution,
           "index_agree": f_index_agree}
INDEX_ONLY_FILTERS = {"index_agree"}       # only offered to the index micros

# ---------------------------------------------------------------------------- the pre-registered menu
# setup -> (parameter variants, max trades per day). research/IDEA_BANK.md is generated from this.
MENU_SETUPS = {
    "orb": ([{"range_min": 5}, {"range_min": 15}, {"range_min": 30}, {"range_min": 60}], 1),
    "orb_vol": ([{"vol_x": 1.0}, {"vol_x": 1.5}], 1),
    "orb_fade": ([{"range_min": 15}, {"range_min": 30}], 1),
    "vwap_rev": ([{"z": 2.0}, {"z": 2.5}], 3),
    "vwap_pullback": ([{"trend_min": 60}, {"trend_min": 90}], 1),
    "gap_fade": ([{"gap": 0.25}], 1),
    "gap_go": ([{"gap": 0.25}], 1),
    "pdh_break": ([{}], 1),
    "pdh_fade": ([{}], 1),
    "on_break": ([{}], 1),
    "on_fade": ([{}], 1),
    "tod_mom": ([{"last_min": 60}, {"last_min": 30}], 1),
    "nr_break": ([{"box_min": 30, "k": 0.12}, {"box_min": 60, "k": 0.18}], 2),
    "extreme_fade": ([{"k": 0.5}], 1),
    "ts_mom": ([{"look_min": 30, "k": 0.3}, {"look_min": 60, "k": 0.3}], 3),
    "open_drive": ([{"k": 0.08}, {"k": 0.12}], 1),
    "vp_div": ([{"vol_ratio": 0.8}], 2),
    "climax_fade": ([{"k": 3.0}, {"k": 4.0}], 3),
    "clv_pressure": ([{"win": 20}, {"win": 60}], 3),
    "persist": ([{"n": 4}, {"n": 5}], 3),
    "rsi_rev": ([{"n": 6, "lo": 20}, {"n": 6, "lo": 10}], 3),
    "boll_fade": ([{"k": 1.0}, {"k": 1.3}], 3),
    "wick_reject": ([{"n": 12, "wick": 0.6}, {"n": 24, "wick": 0.6}], 3),
    "burst_go": ([{"k": 2.5}, {"k": 3.0}], 3),
    "vol_surge_rev": ([{"rank": 0.9}, {"rank": 0.97}], 3),
    "aroon": ([{"n": 30}, {"n": 60}], 3),
}
# Dropped before Stage A because they cannot meet the 60% activity floor by construction (not run, not counted):
STRUCTURAL_DROPS = {
    "gap_fade gap=0.5": "an opening gap of half an average day's range is a rare event, far below 60% of days",
    "gap_go gap=0.5": "same gap test as gap_fade gap=0.5",
    "extreme_fade k=0.75": "price 0.75 of an average day's range from the open happens on a minority of days",
    "extreme_fade k=1.0": "price a full average day's range from the open happens on a small minority of days",
}
MENU_FILTERS = [("regime", "trend"), ("regime", "chop"), ("vol", "high"), ("vol", "low"), ("tod", "morning"),
                ("tod", "midday"), ("tod", "afternoon"), ("dow", "skip_mon"), ("dow", "skip_fri"),
                ("close_loc", "with"), ("close_loc", "against"), ("gap", "small"), ("gap", "large"),
                ("daily_trend", "with"), ("daily_trend", "against"), ("on_range", "large"), ("on_range", "small"),
                ("distribution", "heavy"), ("distribution", "light"), ("index_agree", "with"), ("index_agree", "against")]
STAGE_A_EXIT = {"kind": "bracket", "stop": 0.25, "rr": 1.0}
BRACKET_STOPS, BRACKET_RRS, TIME_HOLDS = (0.15, 0.25, 0.35), (0.5, 1.0, 1.5, 2.0), (30, 60, 120)
MENU_EXITS = (
    [{"kind": "bracket", "stop": s, "rr": rr} for s in BRACKET_STOPS for rr in BRACKET_RRS if not (s == 0.15 and rr == 0.5)]
    + [{"kind": "trail", "stop": s} for s in (0.2, 0.3)]
    + [{"kind": "time", "stop": 0.25, "hold_min": hm} for hm in TIME_HOLDS]
    + [{"kind": "session", "stop": s} for s in (0.25, 0.35)]
)


def filters_for(symbol: str, index_symbols) -> list:
    """The filter menu offered to an instrument (index-only filters are left out for the others)."""
    return [f for f in MENU_FILTERS if f[0] not in INDEX_ONLY_FILTERS or symbol in index_symbols]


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
