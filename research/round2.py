"""Round 2 menu (Connor's instruction of 2026-12-06): strategy types that Round 1 did not test.

Pre-registered in research/IDEA_BANK_ROUND2.md BEFORE any result. That file is the description; this module is
the code. Everything is causal: a value used on bar i is known at the close of bar i (the engine then fills at
the open of bar i+1). Distances are in ADR units (mean regular-session range of the previous 20 sessions).

Cross-market data: XD holds the RESEARCH bars of every instrument (never the holdout), filled by the funnel.
Another instrument's bar with the same timestamp closes at the same instant as ours, so using its close on
our bar i is causal. Missing minutes are forward-filled for at most 3 bars.

Families (the key used for the trial caps in config/round2.yaml):
  xmkt      1. cross-market: catch-up, leader, spread reversion, divergence (index micros only)
  xsec      2. cross-sectional ranking of the 5 instruments (incl. Vibe-Trading alpha translations)
  sess      3. sessions: Asia range in London hours, session handoffs
  event     4. scheduled events (no standalone setup survives the activity pre-registration; filter only)
  imom      5. intraday momentum: noise-area breakout
  regime    6. regime switching (intraday and daily regime)
  ml        8. one gradient-boosting classifier, strict walk-forward
  kronos    9. Kronos forecasts as the entry signal
  other     10. intraday periodicity
(7, the Time Machine, is the Stage A test itself.)
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from config.loader import resolve
from research import compose as cp
from research.backtest.bars import Bars
from research.strategies.base import group_cumsum, register

INDEX = ("MES", "MNQ", "MYM", "M2K")
ALL5 = INDEX + ("MCL",)
ASIA_END = 540                 # 02:00 CT in minutes since the 17:00 CT session open: Asia hands off to London
ROLL_SD_BARS, ROLL_SD_MIN = 7000, 390      # about 5 full sessions of 1-minute bars; at least one session of values

# ============================================================================ cross-market data (research only)
XD: dict[str, pd.DataFrame] = {}
_XV = [0]                      # bumped on every change so per-context caches never serve stale cross data


def set_cross(frames: dict[str, pd.DataFrame]) -> None:
    XD.clear()
    XD.update(frames)
    _XV[0] += 1


def cross_frame(bars: Bars) -> pd.DataFrame:
    """What other instruments may read about this one. Every column is causal per bar."""
    ctx = cp.get_ctx(bars)
    return pd.DataFrame({"open": bars.open, "high": bars.high, "low": bars.low, "close": bars.close,
                         "volume": bars.volume, "adr": ctx.adr, "rth_open": ctx.rth_open,
                         "run_hi": np.where(ctx.rth, ctx.run_hi, np.nan), "run_lo": np.where(ctx.rth, ctx.run_lo, np.nan)},
                        index=bars.index)


@contextmanager
def cross_cut(t_end):
    """Look-ahead check: temporarily remove every cross-market row after t_end."""
    keep = dict(XD)
    try:
        set_cross({k: v[v.index <= t_end] for k, v in keep.items()})
        yield
    finally:
        set_cross(keep)


def _x(ctx, sym: str, col: str) -> np.ndarray:
    """Column `col` of instrument `sym`, aligned to our bars (our own values if sym is this instrument)."""
    b = ctx.bars
    if sym == b.instrument.symbol:
        own = {"open": b.open, "high": b.high, "low": b.low, "close": b.close, "volume": b.volume, "adr": ctx.adr,
               "rth_open": ctx.rth_open, "run_hi": np.where(ctx.rth, ctx.run_hi, np.nan),
               "run_lo": np.where(ctx.rth, ctx.run_lo, np.nan)}
        return own[col]
    cache = ctx.__dict__.setdefault("_xc", {})
    key = (_XV[0], sym, col)
    if key not in cache:
        if sym not in XD:
            cache[key] = np.full(ctx.n, np.nan)
        else:
            cache[key] = XD[sym][col].reindex(b.index).ffill(limit=3).to_numpy(dtype=float)
    return cache[key]


def _others(ctx, group) -> list[str]:
    own = ctx.bars.instrument.symbol
    return [s for s in group if s != own and s in XD]


# ============================================================================ small causal helpers
_lag = cp._lag


def _roll(x, n, fn, min_periods=None):
    return getattr(pd.Series(x).rolling(n, min_periods=min_periods or n), fn)().to_numpy()


def _trail_sd(x: np.ndarray) -> np.ndarray:
    """Standard deviation of the valid values in the previous ~5 sessions, not including the current bar."""
    return pd.Series(x).rolling(ROLL_SD_BARS, min_periods=ROLL_SD_MIN).std().shift(1).to_numpy()


def _nanmean(rows: list[np.ndarray], min_valid: int = 1) -> np.ndarray:
    m = np.vstack(rows)
    k = np.isfinite(m).sum(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(k >= min_valid, np.nansum(m, axis=0) / np.maximum(k, 1), np.nan)


def _daily(ctx) -> pd.DataFrame:
    """One row per trading day (regular-session open and close), cached on the context."""
    if "_daily" not in ctx.__dict__:
        b = ctx.bars
        r = pd.DataFrame({"day": b.day[ctx.rth], "o": b.open[ctx.rth], "c": b.close[ctx.rth]}).groupby("day")
        ctx.__dict__["_daily"] = pd.DataFrame({"open": r["o"].first(), "close": r["c"].last()}).reindex(np.unique(b.day))
    return ctx.__dict__["_daily"]


def _per_bar(ctx, daily_values: pd.Series) -> np.ndarray:
    ud = np.unique(ctx.bars.day)
    return daily_values.reindex(ud).to_numpy(dtype=float)[np.searchsorted(ud, ctx.bars.day)]


# ============================================================================ 1. cross-market (index micros)
def _k_ret(ctx, sym, k):
    c = _x(ctx, sym, "close")
    with np.errstate(invalid="ignore", divide="ignore"):
        return (c - _lag(c, k)) / _x(ctx, sym, "adr")


def s_x_catchup(ctx, p):
    """The other index micros moved over the last k minutes and this one has not (by `z` trailing standard
    deviations of that gap): trade this one in the direction that closes the gap."""
    k = p["k"]
    oth = _others(ctx, INDEX)
    if not oth:
        return np.zeros(ctx.n, bool), np.zeros(ctx.n, bool)
    gap = np.where(ctx.m >= k, _nanmean([_k_ret(ctx, s, k) for s in oth], 2) - _k_ret(ctx, ctx.bars.instrument.symbol, k), np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        z = gap / _trail_sd(gap)
        return z >= p["z"], z <= -p["z"]


def s_x_leader(ctx, p):
    """A named leader makes an unusually large k-minute move (2.5 trailing standard deviations) and this
    instrument has done less than half of it: follow the leader."""
    k, lead = p["k"], p["leader"]
    if lead == ctx.bars.instrument.symbol or lead not in XD:
        return np.zeros(ctx.n, bool), np.zeros(ctx.n, bool)
    lr = np.where(ctx.m >= k, _k_ret(ctx, lead, k), np.nan)
    own = _k_ret(ctx, ctx.bars.instrument.symbol, k)
    with np.errstate(invalid="ignore", divide="ignore"):
        z = lr / _trail_sd(lr)
        return (z >= 2.5) & (own < 0.5 * lr), (z <= -2.5) & (own > 0.5 * lr)


def _rel_move(ctx):
    """Session move of this instrument minus the mean session move of the other index micros (ADR units)."""
    oth = _others(ctx, INDEX)
    if not oth:
        return np.full(ctx.n, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        mv = lambda s: (_x(ctx, s, "close") - _x(ctx, s, "rth_open")) / _x(ctx, s, "adr")
        return mv(ctx.bars.instrument.symbol) - _nanmean([mv(s) for s in oth], 2)


def s_x_spread_rev(ctx, p):
    """Intraday spread reversion: this instrument's session move relative to the other index micros is `z`
    rolling standard deviations away from its rolling mean over `win` minutes: fade it."""
    win = p["win"]
    rel = _rel_move(ctx)
    mu, sd = _roll(rel, win, "mean"), _roll(rel, win, "std")
    with np.errstate(invalid="ignore", divide="ignore"):
        z = np.where((ctx.m >= win) & (sd > 0), (rel - mu) / sd, np.nan)
        return z <= -p["z"], z >= p["z"]


def _break_and_confirm(ctx, near):
    """(new session high, new session low, others near their highs, others near their lows)."""
    c = ctx.bars.close
    same = cp._prev(ctx.bars.day) == ctx.bars.day
    with np.errstate(invalid="ignore"):
        new_hi = same & (ctx.m >= 30) & (c > cp._prev(ctx.run_hi)) & np.isfinite(cp._prev(ctx.run_hi))
        new_lo = same & (ctx.m >= 30) & (c < cp._prev(ctx.run_lo)) & np.isfinite(cp._prev(ctx.run_lo))
        n_hi, n_lo, n_ok = np.zeros(ctx.n, int), np.zeros(ctx.n, int), np.zeros(ctx.n, int)
        for s in _others(ctx, INDEX):
            cs, a = _x(ctx, s, "close"), _x(ctx, s, "adr")
            n_hi += (_x(ctx, s, "run_hi") - cs) <= near * a
            n_lo += (cs - _x(ctx, s, "run_lo")) <= near * a
            n_ok += np.isfinite(cs) & np.isfinite(_x(ctx, s, "run_hi"))
    return new_hi, new_lo, n_hi, n_lo, n_ok


def s_x_div_fade(ctx, p):
    """Divergence: this index makes a new session extreme while NONE of the others is within `near` ADR of
    its own: fade the unconfirmed break."""
    hi, lo, n_hi, n_lo, n_ok = _break_and_confirm(ctx, p["near"])
    return lo & (n_lo == 0) & (n_ok >= 2), hi & (n_hi == 0) & (n_ok >= 2)


def s_x_conf_break(ctx, p):
    """Confirmation: this index makes a new session extreme while at least 2 of the others are within `near`
    ADR of theirs: follow the confirmed break."""
    hi, lo, n_hi, n_lo, _ = _break_and_confirm(ctx, p["near"])
    return hi & (n_hi >= 2), lo & (n_lo >= 2)


# ============================================================================ 2. cross-sectional ranking (5 instruments)
def _xs_top_bottom(ctx, scores: dict[str, np.ndarray], at: np.ndarray):
    """This instrument has the highest / lowest score among at least 4 instruments with a value."""
    own = scores[ctx.bars.instrument.symbol]
    m = np.vstack(list(scores.values()))
    with np.errstate(invalid="ignore"):
        ok = at & np.isfinite(own) & (np.isfinite(m).sum(axis=0) >= 4)
        hi, lo = np.nanmax(np.where(np.isfinite(m), m, -np.inf), axis=0), np.nanmin(np.where(np.isfinite(m), m, np.inf), axis=0)
        return ok & (own >= hi) & (hi > lo), ok & (own <= lo) & (hi > lo)


def _universe(ctx) -> list[str]:
    own = ctx.bars.instrument.symbol
    return [s for s in ALL5 if s == own or s in XD]


def _xs_ret(ctx, look):
    return {s: _k_ret(ctx, s, look) for s in _universe(ctx)}


def s_xs_mom(ctx, p):
    """Every 30 minutes: long if this instrument has the best `look`-minute return (in ADR units) of the 5,
    short if it has the worst."""
    return _xs_top_bottom(ctx, _xs_ret(ctx, p["look"]), (ctx.m >= p["look"]) & (ctx.m % 30 == 29))


def s_xs_rev(ctx, p):
    top, bot = s_xs_mom(ctx, p)
    return bot, top


def s_xs_voladj(ctx, p):
    """Risk-adjusted momentum: `look`-minute change divided by its own realised volatility over the window
    (a path-quality score); long the top of the 5, short the bottom."""
    look, sc = p["look"], {}
    for s in _universe(ctx):
        c = _x(ctx, s, "close")
        sd = _roll(c - _lag(c, 1), look, "std")
        with np.errstate(invalid="ignore", divide="ignore"):
            sc[s] = np.where(sd > 0, (c - _lag(c, look)) / (sd * np.sqrt(look)), np.nan)
    return _xs_top_bottom(ctx, sc, (ctx.m >= look) & (ctx.m % 30 == 29))


def _bars_n(ctx, s, n):
    """Trailing n-minute bar of instrument s ending on each of our bars: open, high, low, close, volume."""
    return (_lag(_x(ctx, s, "open"), n - 1), _roll(_x(ctx, s, "high"), n, "max"), _roll(_x(ctx, s, "low"), n, "min"),
            _x(ctx, s, "close"), _roll(_x(ctx, s, "volume"), n, "sum"))


def _xrank(m: np.ndarray) -> np.ndarray:
    """Cross-sectional percentile rank down each column (instruments are rows); NaN stays NaN."""
    r = rankdata(m, axis=0, nan_policy="omit")
    k = np.isfinite(m).sum(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(np.isfinite(m) & (k >= 4), r / np.maximum(k, 1), np.nan)


def _alpha_signal(ctx, alpha_rows: np.ndarray, n: int):
    syms = _universe(ctx)
    at = (ctx.m >= n) & (ctx.m % n == n - 1)
    return _xs_top_bottom(ctx, {s: alpha_rows[i] for i, s in enumerate(syms)}, at)


def s_xs_a38(ctx, p):
    """alpha101 #38 on trailing n-minute bars: (-rank(ts_rank(close, 10))) * rank(close / open). Long the
    highest alpha value of the 5, short the lowest."""
    n, syms = p["bar"], _universe(ctx)
    tsr, body = [], []
    for s in syms:
        o, _, _, c, _ = _bars_n(ctx, s, n)
        hist = np.vstack([_lag(c, n * j) for j in range(10)])
        with np.errstate(invalid="ignore", divide="ignore"):
            tsr.append(np.where(np.isfinite(hist).all(axis=0), (hist <= hist[0]).sum(axis=0) / 10.0, np.nan))
            body.append(c / o)
    return _alpha_signal(ctx, -_xrank(np.vstack(tsr)) * _xrank(np.vstack(body)), n)


def s_xs_a34(ctx, p):
    """alpha101 #34 on trailing n-minute bars, with returns in place of price changes:
    rank((1 - rank(stddev(ret, 2) / stddev(ret, 5))) + (1 - rank(ret)))."""
    n, syms = p["bar"], _universe(ctx)
    vr, r1 = [], []
    for s in syms:
        c, a = _x(ctx, s, "close"), _x(ctx, s, "adr")
        with np.errstate(invalid="ignore", divide="ignore"):
            rets = np.vstack([(_lag(c, n * j) - _lag(c, n * (j + 1))) / a for j in range(5)])
            s2, s5 = rets[:2].std(axis=0, ddof=1), rets.std(axis=0, ddof=1)
            vr.append(np.where(s5 > 0, s2 / s5, np.nan))
            r1.append(rets[0])
    return _alpha_signal(ctx, (1 - _xrank(np.vstack(vr))) + (1 - _xrank(np.vstack(r1))), n)


def s_xs_a2(ctx, p):
    """alpha101 #2 on trailing n-minute bars: -correlation(rank(delta(log(volume), 2)), rank((close - open) / open), 6)."""
    n, syms = p["bar"], _universe(ctx)
    dv, body = [], []
    for s in syms:
        o, _, _, c, v = _bars_n(ctx, s, n)
        with np.errstate(invalid="ignore", divide="ignore"):
            lv = np.log(np.where(v > 0, v, np.nan))
            dv.append(lv - _lag(lv, 2 * n))
            body.append((c - o) / o)
    ra, rb = _xrank(np.vstack(dv)), _xrank(np.vstack(body))
    out = []
    for i in range(len(syms)):
        a = np.vstack([_lag(ra[i], n * j) for j in range(6)])
        b = np.vstack([_lag(rb[i], n * j) for j in range(6)])
        a, b = a - a.mean(axis=0), b - b.mean(axis=0)
        with np.errstate(invalid="ignore", divide="ignore"):
            den = np.sqrt((a * a).sum(axis=0) * (b * b).sum(axis=0))
            out.append(np.where(den > 0, -(a * b).sum(axis=0) / den, np.nan))
    return _alpha_signal(ctx, np.vstack(out), n)


# ============================================================================ 3. sessions (entries in Globex hours)
def _asia_range(ctx):
    b = ctx.bars
    asia = b.smin < ASIA_END
    g = pd.DataFrame({"day": b.day, "hi": np.where(asia, b.high, -np.inf), "lo": np.where(asia, b.low, np.inf)}).groupby("day")
    hi, lo = g["hi"].cummax().to_numpy(), g["lo"].cummin().to_numpy()
    london = (b.smin >= ASIA_END) & (ctx.m < 0) & np.isfinite(hi) & np.isfinite(lo)
    return np.where(london, hi, np.nan), np.where(london, lo, np.nan)


def s_asia_break(ctx, p):
    """London hours (02:00 CT to the regular-session open): a close beyond the Asia-session range (17:00 to
    02:00 CT) by `buf` ADR: go with the break."""
    hi, lo = _asia_range(ctx)
    c = ctx.bars.close
    with np.errstate(invalid="ignore"):
        return c > hi + p["buf"] * ctx.adr, c < lo - p["buf"] * ctx.adr


def s_asia_fade(ctx, p):
    """London hours: price has closed beyond the Asia range by at least `buf` ADR earlier in the London session,
    the previous bar closed outside the range and this one closes back inside: fade the failed break."""
    hi, lo = _asia_range(ctx)
    c, day = ctx.bars.close, ctx.bars.day
    pc, same = cp._prev(c), cp._prev(day) == day
    with np.errstate(invalid="ignore"):
        was_up = pd.Series((c > hi + p["buf"] * ctx.adr).astype(float)).groupby(day).cummax().to_numpy() > 0
        was_dn = pd.Series((c < lo - p["buf"] * ctx.adr).astype(float)).groupby(day).cummax().to_numpy() > 0
        return same & was_dn & (pc < lo) & (c >= lo), same & was_up & (pc > hi) & (c <= hi)


def _handoff_moves(ctx):
    """Session moves known at the two handoffs, in ADR: Asia (17:00 -> 02:00 CT) on the bar closing at 02:00,
    London (02:00 -> the regular-session open) on the last bar before the open."""
    b = ctx.bars
    g_open = b.open[ctx._ds]
    at_a = b.smin == ASIA_END - 1
    c_0200 = pd.Series(np.where(at_a, b.close, np.nan)).groupby(b.day).ffill().to_numpy()
    at_l = ctx.m == -1
    with np.errstate(invalid="ignore", divide="ignore"):
        return (np.where(at_a, (b.close - g_open) / ctx.adr, np.nan), np.where(at_l, (b.close - c_0200) / ctx.adr, np.nan))


def s_handoff_mom(ctx, p):
    """Session handoff momentum: trade London in the direction of the Asia session, and the US open in the
    direction of the London session, when that session moved more than `k` ADR."""
    a, l = _handoff_moves(ctx)
    mv = np.where(np.isfinite(a), a, l)
    with np.errstate(invalid="ignore"):
        return mv > p["k"], mv < -p["k"]


def s_handoff_rev(ctx, p):
    long, short = s_handoff_mom(ctx, p)
    return short, long


# ============================================================================ 5. intraday momentum: noise area
def _by_minute_mean(ctx, values: np.ndarray, days: int, min_days: int, stat: str = "mean") -> np.ndarray:
    """For each regular-session bar: the mean (or std) of `values` at the same session minute over the
    previous `days` sessions (today excluded)."""
    rth = ctx.rth
    t = pd.DataFrame({"day": ctx.bars.day[rth], "m": ctx.m[rth], "v": values[rth]}).pivot_table(index="day", columns="m", values="v", aggfunc="last")
    r = getattr(t.rolling(days, min_periods=min_days), stat)().shift(1)
    out = np.full(ctx.n, np.nan)
    di, mi = t.index.get_indexer(ctx.bars.day[rth]), t.columns.get_indexer(ctx.m[rth])
    out[rth] = r.to_numpy()[di, mi]
    return out


def s_noise_break(ctx, p):
    """Noise-area breakout (Zarattini, Aziz and Barbon 2024): at each half hour, price outside
    open +/- mult x (average absolute move from the open at this minute over the last 14 sessions); the upper
    band is anchored at the higher of today's open and yesterday's close, the lower at the lower. Go with it."""
    c = ctx.bars.close
    with np.errstate(invalid="ignore", divide="ignore"):
        sigma = _by_minute_mean(ctx, np.abs(c - ctx.rth_open) / ctx.adr, 14, 10) * ctx.adr
        at = ctx.rth & (ctx.m % 30 == 29)
        up = np.fmax(ctx.rth_open, ctx.prev_close) + p["mult"] * sigma
        dn = np.fmin(ctx.rth_open, ctx.prev_close) - p["mult"] * sigma
        return at & (c > up), at & (c < dn)


# ============================================================================ 6. regime switching
def s_rs_intra(ctx, p):
    """Intraday regime switch, decided every 30 minutes from today's bars only. Efficiency ratio of the session
    so far (net move / sum of absolute 5-minute moves): at or above `er_hi` = trend day, follow the session
    move; at or below `er_lo` = range day, fade a close 1 standard deviation or more from session VWAP."""
    c = ctx.bars.close
    step = ctx.rth & (ctx.m % 5 == 4) & (ctx.m >= 4)
    path = group_cumsum(np.where(step, np.abs(c - _lag(c, 5)), 0.0), ctx._ds)
    with np.errstate(invalid="ignore", divide="ignore"):
        net = c - ctx.rth_open
        er = np.where(path > 0, np.abs(net) / path, np.nan)
        at = ctx.rth & (ctx.m >= 59) & (ctx.m % 30 == 29)
        trend, rng = at & (er >= p["er_hi"]), at & (er <= p["er_lo"])
        return (trend & (net > 0)) | (rng & (ctx.vwap_z <= -1.0)), (trend & (net < 0)) | (rng & (ctx.vwap_z >= 1.0))


def s_rs_daily(ctx, p):
    """Daily regime switch, known before the open. gate = rv: 30-day realised volatility in the top third of
    its last 250 days = trend regime, bottom third = range regime (claude-trading-skills drawdown/volatility
    calculator). gate = er: 5-day efficiency ratio >= 0.5 = trend, <= 0.25 = range. In a trend regime follow a
    60-minute move of 0.15 ADR or more (checked every 30 minutes); in a range regime fade it."""
    if p["gate"] == "rv":
        d = _daily(ctx)
        rv = (d["close"].diff() / ctx_adr_daily(ctx)).rolling(30, min_periods=30).std()
        pct = rv.rolling(250, min_periods=120).rank(pct=True).shift(1)
        x = _per_bar(ctx, pct)
        with np.errstate(invalid="ignore"):
            trend, rng = x >= 2 / 3, x <= 1 / 3
    else:
        with np.errstate(invalid="ignore"):
            trend, rng = ctx.er5 >= 0.5, ctx.er5 <= 0.25
    c = ctx.bars.close
    with np.errstate(invalid="ignore", divide="ignore"):
        mom = np.where(ctx.rth & (ctx.m >= 60) & (ctx.m % 30 == 29), (c - _lag(c, 60)) / ctx.adr, np.nan)
        up, dn = mom >= 0.15, mom <= -0.15
        return (trend & up) | (rng & dn), (trend & dn) | (rng & up)


def ctx_adr_daily(ctx) -> pd.Series:
    """ADR per trading day (the value every bar of that day carries)."""
    ud, first = np.unique(ctx.bars.day, return_index=True)
    return pd.Series(ctx.adr[first], index=ud)


# ============================================================================ 10. intraday periodicity
def s_periodicity(ctx, p):
    """Intraday periodicity (Heston, Korajczyk and Sadka 2010): the return of a given half hour of the session
    tends to repeat on later days. At the end of each half hour, look at the NEXT half hour's return over the
    previous `days` sessions; if its t-statistic is 1 or more in either direction, trade that direction."""
    c, days = ctx.bars.close, p["days"]
    rth, slot = ctx.rth, ctx.m // 30
    end = rth & (ctx.m % 30 == 29)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.where(end & (ctx.m >= 29), (c - _lag(c, 30)) / ctx.adr, np.nan)      # return of the half hour ending here
    t = pd.DataFrame({"day": ctx.bars.day[end], "slot": slot[end], "r": r[end]}).pivot_table(index="day", columns="slot", values="r", aggfunc="last")
    roll = t.rolling(days, min_periods=days)
    with np.errstate(invalid="ignore", divide="ignore"):
        tstat = (roll.mean() / (roll.std() / np.sqrt(days))).shift(1)               # previous days only
    out = np.full(ctx.n, np.nan)
    idx = np.flatnonzero(end)
    di, si = t.index.get_indexer(ctx.bars.day[idx]), t.columns.get_indexer(slot[idx] + 1)   # the NEXT slot
    ok = (di >= 0) & (si >= 0)
    out[idx[ok]] = tstat.to_numpy()[di[ok], si[ok]]
    with np.errstate(invalid="ignore"):
        return out >= 1.0, out <= -1.0


# ============================================================================ 8. machine learning (one classifier)
ML_FIRST_TRAIN_DAYS, ML_STEP_DAYS, ML_EMBARGO_DAYS = 120, 60, 1
ML_MODELS = {"shallow": dict(max_depth=3, max_iter=150, learning_rate=0.05),
             "deep": dict(max_depth=6, max_iter=300, learning_rate=0.03)}
ML_Q = 0.15                    # trade the top / bottom 15% of predictions (threshold from earlier predictions only)


def ml_features(ctx, fs: str) -> pd.DataFrame:
    """Causal features per bar. fs = own (price, volume, time) or cross (own + the other instruments)."""
    b, c, adr = ctx.bars, ctx.bars.close, ctx.adr
    own = b.instrument.symbol
    f = {}
    with np.errstate(invalid="ignore", divide="ignore"):
        for k in (1, 5, 15, 30, 60):
            f[f"r{k}"] = (c - _lag(c, k)) / adr
        rng = ctx.run_hi - ctx.run_lo
        f["sess"] = (c - ctx.rth_open) / adr
        f["pos"] = np.where(rng > 0, (c - ctx.run_lo) / rng, 0.5)
        f["rng"] = rng / adr
        f["vwap_z"], f["gap"] = ctx.vwap_z, ctx.gap
        f["d_pc"], f["d_ph"], f["d_pl"] = (c - ctx.prev_close) / adr, (c - ctx.prev_high) / adr, (c - ctx.prev_low) / adr
        d1 = c - _lag(c, 1)
        for k in (15, 60):
            f[f"rv{k}"] = _roll(d1, k, "std") * np.sqrt(k) / adr
        v = b.volume.astype(float)
        f["vr5"], f["vr30"] = _roll(v, 5, "mean") / _roll(v, 60, "mean"), _roll(v, 30, "mean") / _roll(v, 390, "mean")
        clv = ((c - b.low) - (b.high - c)) / np.maximum(b.high - b.low, 1e-12)
        f["clv15"] = _roll(clv * v, 15, "sum") / _roll(v, 15, "sum")
        f["m"], f["dow"] = ctx.m.astype(float), ctx.dow.astype(float)
        f["onr"], f["er5"], f["volreg"] = (ctx.on_high - ctx.on_low) / adr, ctx.er5, adr / ctx.adr_med
        if fs == "cross":
            for s in ALL5:
                if s != own:
                    for k in (5, 15, 60):
                        f[f"{s}_r{k}"] = _k_ret(ctx, s, k)
            oth = [s for s in INDEX if s != own]
            for k in (5, 15):
                f[f"gap{k}"] = _nanmean([_k_ret(ctx, s, k) for s in oth]) - f[f"r{k}"]
    return pd.DataFrame(f)


def ml_predict(ctx, fs: str, h: int, model: str) -> tuple[np.ndarray, np.ndarray]:
    """Walk-forward predictions -> (long, short) per bar. Blocks of 60 trading days; each block is predicted by
    a model fitted on every earlier day except the last one before the block (embargo). Labels never cross a
    session, so a one-day gap also purges them. The first 120 days are never traded."""
    cache = ctx.__dict__.setdefault("_ml", {})
    key = (_XV[0], fs, h, model)
    if key in cache:
        return cache[key]
    from sklearn.ensemble import HistGradientBoostingClassifier
    b, c = ctx.bars, ctx.bars.close
    dec = ctx.rth & (ctx.m >= 30) & (ctx.m % 5 == 4) & (ctx.m < ctx.session_len - 20) & np.isfinite(ctx.adr)
    fut = np.r_[c[h:], np.full(h, np.nan)]
    day_ahead = np.r_[b.day[h:], np.full(h, -1)]
    lab_ok = dec & (day_ahead == b.day) & (ctx.m + h < ctx.session_len) & (fut != c) & np.isfinite(fut)
    X = np.array(ml_features(ctx, fs).to_numpy(dtype=float), dtype=float, copy=True)
    X[~np.isfinite(X)] = np.nan                       # the model treats NaN as "missing"
    y = (fut > c).astype(int)
    ud = np.unique(b.day)
    long, short = np.zeros(ctx.n, bool), np.zeros(ctx.n, bool)
    past_preds: list[np.ndarray] = []
    for start in range(ML_FIRST_TRAIN_DAYS, len(ud), ML_STEP_DAYS):
        train_end = ud[start - 1 - ML_EMBARGO_DAYS]
        tr = np.flatnonzero(lab_ok & (b.day <= train_end))
        te = np.flatnonzero(dec & (b.day >= ud[start]) & (b.day <= ud[min(start + ML_STEP_DAYS, len(ud)) - 1]))
        if len(tr) < 2000 or not len(te) or len(np.unique(y[tr])) < 2:
            continue
        clf = HistGradientBoostingClassifier(**ML_MODELS[model], min_samples_leaf=200, l2_regularization=1.0,
                                             early_stopping=False, random_state=0)
        cols = np.flatnonzero(np.isfinite(X[tr]).any(axis=0))      # features with no value yet in the training window are left out
        clf.fit(X[tr][:, cols], y[tr])
        pte = clf.predict_proba(X[te][:, cols])[:, 1]
        ref = np.concatenate(past_preds) if past_preds else clf.predict_proba(X[tr][:, cols])[:, 1]
        hi, lo = np.quantile(ref, 1 - ML_Q), np.quantile(ref, ML_Q)
        long[te], short[te] = pte >= hi, pte <= lo
        past_preds.append(pte)
    cache[key] = (long, short)
    return cache[key]


def s_ml(ctx, p):
    """One gradient-boosting classifier predicting the direction of the next `h` minutes; trade its most
    confident 15% on each side."""
    return ml_predict(ctx, p["fs"], p["h"], p["model"])


# ============================================================================ 9. Kronos forecasts
KRONOS: dict[str, pd.DataFrame] = {}       # symbol -> forecast change in ADR per horizon column ("h3", "h6"), by timestamp
KRONOS_MIN_MOVE = 0.05


def s_kronos(ctx, p):
    """Kronos-mini forecast made at each half hour from the previous 5-minute bars only: trade the direction of
    the forecast close `h` five-minute bars ahead when the forecast move is at least 0.05 ADR."""
    sym = ctx.bars.instrument.symbol
    if sym not in KRONOS:
        return np.zeros(ctx.n, bool), np.zeros(ctx.n, bool)
    f = KRONOS[sym][f"h{p['h']}"].reindex(ctx.bars.index).to_numpy(dtype=float)
    with np.errstate(invalid="ignore"):
        return f >= KRONOS_MIN_MOVE, f <= -KRONOS_MIN_MOVE


# ============================================================================ context filters new in Round 2
_EVENTS: dict[str, set[int]] = {}


def event_days(kind: str) -> set[int]:
    """Trading-day ordinals of scheduled events. kind = macro (CPI, Employment Situation, FOMC decision) or
    eia (Weekly Petroleum Status Report). Dates come from official calendars (config/events/*.csv)."""
    if kind not in _EVENTS:
        df = pd.read_csv(resolve(f"config/events/{kind}.csv"), comment="#")
        _EVENTS[kind] = {date.fromisoformat(str(d)).toordinal() for d in df["date"]}
    return _EVENTS[kind]


def f_event(ctx, p):
    """avoid = no entries on scheduled-event days: CPI, Employment Situation and FOMC decision days for the
    index micros; the EIA petroleum report day for MCL. The dates are published in advance."""
    days = event_days("eia" if ctx.bars.instrument.symbol == "MCL" else "macro")
    return cp._both(~np.isin(ctx.bars.day, np.fromiter(days, dtype=np.int64, count=len(days))))


def f_persist(ctx, p):
    """Persistence regime from a variance ratio over the last 240 minutes (15-minute changes against
    1-minute changes): trend = ratio >= 1.1, revert = ratio <= 0.9. Stands in for the Hurst gate of the
    nautilus_trader hurst_vpin example (same idea, cheaper to compute)."""
    c = ctx.bars.close
    with np.errstate(invalid="ignore", divide="ignore"):
        v1, v15 = _roll(c - _lag(c, 1), 240, "var"), _roll(c - _lag(c, 15), 240, "var")
        vr = np.where(v1 > 0, v15 / (15.0 * v1), np.nan)
        return cp._both((vr >= 1.1) if p["state"] == "trend" else (vr <= 0.9))


FILTERS2 = {"event": f_event, "persist": f_persist}

# ============================================================================ the pre-registered Round 2 menu
FAST = {"kind": "bracket", "stop": 0.10, "rr": 1.0}       # Stage A exit for ideas with a horizon of minutes
SWING = {"kind": "bracket", "stop": 0.25, "rr": 1.0}      # Stage A exit for everything else (same as Round 1)
# name -> fn, variants, max trades/day, family, instruments, entry window, Stage A exit
SETUPS2 = {
    "x_catchup": (s_x_catchup, [{"k": 5, "z": 2.0}, {"k": 5, "z": 2.5}, {"k": 15, "z": 2.0}], 3, "xmkt", INDEX, "rth", FAST),
    "x_leader": (s_x_leader, [{"leader": "MNQ", "k": 1}, {"leader": "MNQ", "k": 3}, {"leader": "MES", "k": 1}, {"leader": "MES", "k": 3}], 3, "xmkt", INDEX, "rth", FAST),
    "x_spread_rev": (s_x_spread_rev, [{"win": 60, "z": 2.0}, {"win": 120, "z": 2.0}, {"win": 60, "z": 2.5}], 3, "xmkt", INDEX, "rth", FAST),
    "x_div_fade": (s_x_div_fade, [{"near": 0.05}, {"near": 0.10}], 3, "xmkt", INDEX, "rth", SWING),
    "x_conf_break": (s_x_conf_break, [{"near": 0.05}, {"near": 0.10}], 3, "xmkt", INDEX, "rth", SWING),
    "xs_mom": (s_xs_mom, [{"look": 30}, {"look": 90}], 3, "xsec", ALL5, "rth", SWING),
    "xs_rev": (s_xs_rev, [{"look": 30}, {"look": 90}], 3, "xsec", ALL5, "rth", SWING),
    "xs_voladj": (s_xs_voladj, [{"look": 60}, {"look": 120}], 3, "xsec", ALL5, "rth", SWING),
    "xs_a38": (s_xs_a38, [{"bar": 15}], 3, "xsec", ALL5, "rth", SWING),
    "xs_a34": (s_xs_a34, [{"bar": 15}], 3, "xsec", ALL5, "rth", SWING),
    "xs_a2": (s_xs_a2, [{"bar": 15}], 3, "xsec", ALL5, "rth", SWING),
    "asia_break": (s_asia_break, [{"buf": 0.0}, {"buf": 0.05}], 2, "sess", ALL5, "globex", SWING),
    "asia_fade": (s_asia_fade, [{"buf": 0.0}, {"buf": 0.05}], 2, "sess", ALL5, "globex", SWING),
    "handoff_mom": (s_handoff_mom, [{"k": 0.0}, {"k": 0.10}], 2, "sess", ALL5, "globex", SWING),
    "handoff_rev": (s_handoff_rev, [{"k": 0.0}, {"k": 0.10}], 2, "sess", ALL5, "globex", SWING),
    "noise_break": (s_noise_break, [{"mult": 1.0}, {"mult": 1.5}], 3, "imom", ALL5, "rth", SWING),
    "rs_intra": (s_rs_intra, [{"er_hi": 0.30, "er_lo": 0.12}, {"er_hi": 0.40, "er_lo": 0.08}], 3, "regime", ALL5, "rth", SWING),
    "rs_daily": (s_rs_daily, [{"gate": "rv"}, {"gate": "er"}], 3, "regime", ALL5, "rth", SWING),
    "periodicity": (s_periodicity, [{"days": 10}, {"days": 30}], 3, "other", ALL5, "rth", FAST),
    "ml": (s_ml, [{"fs": fs, "h": h, "model": m} for fs in ("own", "cross") for h in (15, 30) for m in ("shallow", "deep")], 3, "ml", ALL5, "rth", FAST),
    "kronos": (s_kronos, [{"h": 3}, {"h": 6}], 3, "kronos", INDEX, "rth", FAST),
}
FAMILIES = {"xmkt": "1. Cross-market", "xsec": "2. Cross-sectional ranking", "sess": "3. Sessions", "event": "4. Scheduled events",
            "imom": "5. Intraday momentum", "regime": "6. Regime switching", "ml": "8. Machine learning",
            "kronos": "9. Kronos", "other": "10. Other documented effects"}
# x_leader is not offered to the leader itself
def offered(setup: str, variant: dict, sym: str) -> bool:
    return sym in SETUPS2[setup][4] and variant.get("leader") != sym


MENU_FILTERS2 = [("event", "avoid"), ("persist", "trend"), ("persist", "revert"), ("tod", "morning"), ("tod", "midday"),
                 ("tod", "afternoon"), ("vol", "high"), ("vol", "low")]
R2_STOPS, R2_RRS, R2_HOLDS = (0.10, 0.20, 0.30), (1.0, 1.5, 2.0), (15, 30, 60)
MENU_EXITS2 = ([{"kind": "bracket", "stop": s, "rr": rr} for s in R2_STOPS for rr in R2_RRS]
               + [{"kind": "trail", "stop": s} for s in (0.15, 0.25)]
               + [{"kind": "time", "stop": 0.20, "hold_min": hm} for hm in R2_HOLDS]
               + [{"kind": "session", "stop": s} for s in (0.20, 0.30)])


@register
class Composed2(cp.Composed):
    """Round 2 composed strategy: the Round 2 setups, Round 1 + Round 2 filters, and an entry window that can
    include Globex hours."""
    name = "composed2"

    def _prepare(self, bars: Bars) -> None:
        p, ctx = self.p, cp.get_ctx(bars)
        fn, _, _, _, _, window, _ = SETUPS2[p["setup"]]
        long, short = fn(ctx, p["setup_params"])
        for name, state in p["filters"]:
            al, as_ = (FILTERS2.get(name) or cp.FILTERS[name])(ctx, {"state": state})
            long, short = long & al, short & as_
        ok = (ctx.m < ctx.session_len - self.LAST_ENTRY_BEFORE_CLOSE_MIN) & np.isfinite(ctx.adr) & (ctx.adr > 0)
        ok &= ctx.rth if window == "rth" else (bars.smin < cp.session_minute(bars.instrument.rth_end))
        long, short = np.asarray(long, bool) & ok, np.asarray(short, bool) & ok
        k = p["delay_bars"]
        if k:
            same = np.r_[np.zeros(k, bool), bars.day[k:] == bars.day[:-k]]
            long = np.r_[np.zeros(k, bool), long[:-k]] & same & ok
            short = np.r_[np.zeros(k, bool), short[:-k]] & same & ok
        short &= ~long
        self.long_sig, self.short_sig, self.adr = long, short, ctx.adr
        self._cand = np.flatnonzero(long | short)


class Menu2:
    """The Round 2 menu as the funnel sees it."""
    name, strategy = "round2", "composed2"
    exits = MENU_EXITS2

    def stage_a(self, sym: str) -> list[tuple[str, dict]]:
        return [(fam, self.spec(s, v)) for s, (_, variants, _, fam, _, _, _) in SETUPS2.items() for v in variants
                if offered(s, v, sym)]

    def family(self, setup: str) -> str:
        return SETUPS2[setup][3]

    def offered(self, setup: str, params: dict, sym: str) -> bool:
        return offered(setup, params, sym)

    def spec(self, setup, setup_params, filters=(), exit_=None, delay_bars=0) -> dict:
        if len(filters) > 2:
            raise ValueError("at most 2 context filters per strategy")
        return {"qty": 1, "entry_start": "rth_start", "entry_end": "rth_end", "max_trades_per_day": SETUPS2[setup][2],
                "setup": setup, "setup_params": dict(setup_params), "filters": [list(f) for f in filters],
                "exit": dict(exit_ or SETUPS2[setup][6]), "delay_bars": int(delay_bars)}

    def filters(self, sym: str, index_symbols) -> list:
        return [f for f in MENU_FILTERS2 if f[0] not in cp.INDEX_ONLY_FILTERS or sym in index_symbols]

    def exit_neighbours(self, k: int) -> list[int]:
        ex, out = MENU_EXITS2[k], []
        for j, o in enumerate(MENU_EXITS2):
            if j == k or o["kind"] != ex["kind"]:
                continue
            if ex["kind"] == "bracket":
                if abs(R2_STOPS.index(o["stop"]) - R2_STOPS.index(ex["stop"])) + abs(R2_RRS.index(o["rr"]) - R2_RRS.index(ex["rr"])) == 1:
                    out.append(j)
            elif ex["kind"] == "time":
                if abs(R2_HOLDS.index(o["hold_min"]) - R2_HOLDS.index(ex["hold_min"])) == 1:
                    out.append(j)
            else:
                out.append(j)
        return out

    def prepare(self, run) -> None:
        cp.CROSS.clear()
        for s in run.index_group:
            cp.CROSS[s] = cp.session_move(run.data(s)["research"])
        set_cross({s: cross_frame(run.data(s)["research"]) for s in run.cfg["instruments"]})
        KRONOS.clear()                 # forecasts made by research/kronos_forecast.py (absent = the setup never signals)
        if run.source != "synthetic":
            for s in INDEX:
                for which in ("research", "screen"):
                    f = resolve(f"data/store/kronos/{s}_{which}.parquet")
                    if f.exists():
                        KRONOS[s] = pd.read_parquet(f)
                        break

    @contextmanager
    def cut(self, t_end):
        keep = dict(cp.CROSS)
        try:
            for k_, v_ in keep.items():
                cp.CROSS[k_] = v_[v_.index <= t_end]
            with cross_cut(t_end):
                yield
        finally:
            cp.CROSS.clear()
            cp.CROSS.update(keep)

    label = staticmethod(cp.label)


MENU = Menu2()
