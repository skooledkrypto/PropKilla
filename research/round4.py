"""Round 4 menu (Connor, 2026-12-07: "exhaust all free strategy options before giving up").

Pre-registered in research/IDEA_BANK_ROUND4.md BEFORE any result. That file is the description; this module is the
code. Same data, same gates, same funnel as Round 3 Track A (components judged on edge alone, then a book).

What is new here is what Rounds 1 to 3 could not test:
  * ONE-SIDED ideas (long only): overnight drift, turn of the month, options-expiry week, VIX spike. The matched
    random-DIRECTION baseline is blind to them, so they get random-TIMING baselines (see `time_machine`).
  * free outside DAILY data (VIX, 10-year Treasury yield) as a signal; values dated D are used only after D.
  * a daily trend sign traded intraday, the Sunday-reopen gap, and TWO-LEG index pairs (a synthetic instrument).

Everything is causal: a value used on bar i is known at the close of bar i (the engine fills at the open of i+1).
"""
from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

import numpy as np
import pandas as pd

from data import external as ext
from research import compose as cp
from research import round2 as r2
from research import round3 as r3
from research.backtest.bars import Bars, session_minute
from research.backtest.engine import Signal
from research.strategies.base import Strategy, register

INDEX, ALL5 = r2.INDEX, r2.ALL5
# two-leg pairs: name -> (leg A, contracts of A, leg B, contracts of B). Long the pair = long A, short B.
# Contract counts are fixed and make the two legs roughly equal in dollars (2026 prices).
PAIRS = {"MNQ_MES": ("MNQ", 2, "MES", 3), "MYM_MES": ("MYM", 3, "MES", 2), "M2K_MES": ("M2K", 3, "MES", 1)}
PAIR_OFFSET = 1_000_000.0          # keeps the synthetic price positive; only differences are ever used
PAIR_TICK = 0.5                    # the pair is priced in dollars, in steps of $0.50


# ============================================================================ helpers
def _first_at(ctx, t_smin: int, width: int = 15) -> np.ndarray:
    """The first bar of each trading day whose open is in [t, t + width) minutes (overnight minutes can be missing)."""
    b = ctx.bars
    w = (b.smin >= t_smin) & (b.smin < t_smin + width)
    return w & (pd.Series(w.astype(np.int64)).groupby(b.day).cumsum().to_numpy() == 1)


def _none(ctx) -> np.ndarray:
    return np.zeros(ctx.n, dtype=bool)


def _days(ctx) -> np.ndarray:
    return np.unique(ctx.bars.day)


def _asof_bar(ctx, values: pd.Series) -> np.ndarray:
    """An outside daily series as a per-bar array: on trading day X, the last value dated before X."""
    return r2._per_bar(ctx, ext.asof(values, _days(ctx)))


def is_tom(o: int) -> bool:
    """Turn of the month by the weekday calendar (holidays ignored, so it is known in advance): the last weekday of
    a month and the first three weekdays of the next."""
    d = date.fromordinal(int(o))
    if d.weekday() > 4:
        return False
    n = d + timedelta(days=1)
    while n.weekday() > 4:
        n += timedelta(days=1)
    if n.month != d.month:
        return True
    k, x = 0, date(d.year, d.month, 1)
    while x <= d:
        k += x.weekday() < 5
        x += timedelta(days=1)
    return k <= 3


def is_opex_week(o: int) -> bool:
    """Monday to Friday of the week that holds the third Friday of the month (monthly options expiry)."""
    d = date.fromordinal(int(o))
    fri = d + timedelta(days=4 - d.weekday())
    return d.weekday() <= 4 and 15 <= fri.day <= 21


def _day_flag(ctx, fn) -> np.ndarray:
    ud = _days(ctx)
    return r2._per_bar(ctx, pd.Series([float(fn(x)) for x in ud], index=ud)) > 0


# ============================================================================ overnight (index micros, Globex hours)
ON_T0, ON_HOLD = "01:00", 120      # the European-open window of Boyarchenko, Larsen and Whelan: 02:00 to 04:00 New York


def s_on_drift(ctx, p):
    """Overnight drift: long at clock time `t0`, held `hold` minutes (the exit is the clock, see the exit menu)."""
    return _first_at(ctx, session_minute(p["t0"])), _none(ctx)


def s_on_dip(ctx, p):
    """Overnight drift after a down day: long at 01:00 CT for 120 minutes, only when the previous regular session
    closed at least `k` ADR below the close before it."""
    d = r3._dly(ctx)
    ret = d["close"].diff() / r2.ctx_adr_daily(ctx).reindex(d.index)
    down = (ret <= -p["k"]).shift(1, fill_value=False)
    return _first_at(ctx, session_minute(ON_T0)) & (r2._per_bar(ctx, down.astype(float)) > 0), _none(ctx)


# ============================================================================ calendar (index micros, long only)
def s_tom(ctx, p):
    return r3._open_bar(ctx) & _day_flag(ctx, is_tom), _none(ctx)


def s_opex(ctx, p):
    return r3._open_bar(ctx) & _day_flag(ctx, is_opex_week), _none(ctx)


# ============================================================================ daily trend sign, traded intraday
def s_d_trend(ctx, p):
    """Time-series momentum on daily closes: yesterday's close against the close `n` sessions before it. Up: long
    from today's open. Down: short."""
    c = r3._dly(ctx)["close"]
    mom = r2._per_bar(ctx, (c - c.shift(p["n"])).shift(1))
    at = r3._open_bar(ctx)
    with np.errstate(invalid="ignore"):
        return at & (mom > 0), at & (mom < 0)


# ============================================================================ free outside data (index micros)
def s_vix_spike(ctx, p):
    """Long from the open when the last VIX close is at least (1 + k) times the average of the 10 closes before it."""
    v = ext.series("vix")
    ratio = _asof_bar(ctx, v / v.rolling(10).mean().shift(1))
    with np.errstate(invalid="ignore"):
        return r3._open_bar(ctx) & (ratio >= 1.0 + p["k"]), _none(ctx)


def s_vix_div(ctx, p):
    """VIX and the index moved the SAME way yesterday (they normally move opposite). Both up: short from the open.
    Both down: long."""
    dv = _asof_bar(ctx, ext.series("vix").diff())
    dc = r2._per_bar(ctx, r3._dly(ctx)["close"].diff().shift(1))
    at = r3._open_bar(ctx)
    with np.errstate(invalid="ignore"):
        return at & (dv < 0) & (dc < 0), at & (dv > 0) & (dc > 0)


def s_yld_shock(ctx, p):
    """The 10-year Treasury yield moved `k` or more of its usual daily move (standard deviation of the 20 changes
    before it). Yield up: short the index from the next open. Yield down: long."""
    dy = ext.series("y10").diff()
    z = _asof_bar(ctx, dy / dy.rolling(20).std().shift(1))
    at = r3._open_bar(ctx)
    with np.errstate(invalid="ignore"):
        return at & (z <= -p["k"]), at & (z >= p["k"])


# ============================================================================ the Sunday reopen (all 5)
def _week_gap(ctx) -> np.ndarray:
    """On the first bar of the first trading day of a week: that bar's open minus the last close of the previous
    trading day. NaN elsewhere."""
    b = ctx.bars
    first = np.zeros(ctx.n, dtype=bool)
    first[ctx._ds] = True
    monday = np.array([int(x) - date.fromordinal(int(x)).weekday() for x in b.day])
    prev_close, prev_monday = cp._prev(b.close), cp._prev(monday.astype(float))
    new_week = first & (b.smin < 15) & np.isfinite(prev_monday) & (monday != prev_monday)
    return np.where(new_week, b.open - prev_close, np.nan)


def s_wk_gap_fade(ctx, p):
    g = _week_gap(ctx)
    with np.errstate(invalid="ignore"):
        return g < 0, g > 0


def s_wk_gap_go(ctx, p):
    long, short = s_wk_gap_fade(ctx, p)
    return short, long


# ============================================================================ two-leg pairs (synthetic instrument)
def s_pair_rev(ctx, p):
    """Pair value (dollars) against its rolling mean over `win` minutes of the regular session: `z` standard
    deviations above: short the pair. Below: long."""
    c, w = ctx.bars.close, p["win"]
    s = pd.Series(c)
    z = ((s - s.rolling(w).mean()) / s.rolling(w).std().replace(0.0, np.nan)).to_numpy()
    ok = ctx.rth & (ctx.m >= w)
    with np.errstate(invalid="ignore"):
        return ok & (z <= -p["z"]), ok & (z >= p["z"])


def pair_instrument(name: str, instruments: dict):
    a, qa, b, qb = PAIRS[name]
    return replace(instruments[b], symbol=name, name=f"{qa} {a} against {qb} {b}", tick_size=PAIR_TICK, tick_value=PAIR_TICK)


def pair_costs(name: str, instruments: dict, costs: dict):
    """One pair = qa + qb contracts: commissions add up; slippage is each leg's own ticks, in dollars."""
    a, qa, b, qb = PAIRS[name]
    ca, cb = costs[a], costs[b]
    slip = qa * ca.slippage_ticks_per_side * instruments[a].tick_value + qb * cb.slippage_ticks_per_side * instruments[b].tick_value
    return replace(ca, commission_per_contract_round_turn=qa * ca.commission_per_contract_round_turn + qb * cb.commission_per_contract_round_turn,
                   slippage_ticks_per_side=slip / PAIR_TICK, target_slippage_ticks=slip / PAIR_TICK,
                   limit_requires_trade_through_ticks=0)


def pair_bars(name: str, legs: dict[str, Bars], instruments: dict) -> Bars:
    """1-minute bars of the pair's dollar value from minutes where BOTH legs traded. High and low are the higher and
    lower of open and close: the legs' own highs and lows do not happen at the same moment, so a stop on the pair is
    only ever checked at a bar's open or close (the bot would watch the pair and exit both legs at market)."""
    a, qa, b, qb = PAIRS[name]
    A, B = legs[a], legs[b]
    ia, ib = instruments[a], instruments[b]
    fa = pd.DataFrame({"oa": A.open, "ca": A.close, "va": A.volume}, index=A.index)
    fb = pd.DataFrame({"ob": B.open, "cb": B.close, "vb": B.volume}, index=B.index)
    j = fa.join(fb, how="inner")
    o = qa * ia.point_value * j["oa"] - qb * ib.point_value * j["ob"] + PAIR_OFFSET
    c = qa * ia.point_value * j["ca"] - qb * ib.point_value * j["cb"] + PAIR_OFFSET
    df = pd.DataFrame({"open": o, "high": np.maximum(o, c), "low": np.minimum(o, c), "close": c,
                       "volume": np.minimum(j["va"] / qa, j["vb"] / qb)}, index=j.index)
    return Bars.from_df(df, pair_instrument(name, instruments))


# ============================================================================ the pre-registered Round 4 menu
SWING, DAY = dict(r3.SWING), dict(r3.DAY)
CLOCK_STOP = 0.50
PAIR_SYMS = tuple(PAIRS)
# name -> (function, max trades per day, entry window, Stage A exit or None for a clock exit, markets)
SETUPS4 = {
    "on_drift": (s_on_drift, 1, "globex", None, INDEX),
    "on_dip": (s_on_dip, 1, "globex", None, INDEX),
    "tom": (s_tom, 1, "rth", DAY, INDEX),
    "opex": (s_opex, 1, "rth", DAY, INDEX),
    "d_trend": (s_d_trend, 1, "rth", DAY, ALL5),
    "vix_spike": (s_vix_spike, 1, "rth", DAY, INDEX),
    "vix_div": (s_vix_div, 1, "rth", DAY, INDEX),
    "yld_shock": (s_yld_shock, 1, "rth", DAY, INDEX),
    "wk_gap_fade": (s_wk_gap_fade, 1, "globex", SWING, ALL5),
    "wk_gap_go": (s_wk_gap_go, 1, "globex", SWING, ALL5),
    "pair_rev": (s_pair_rev, 3, "rth", SWING, PAIR_SYMS),
}
# (setup, variant, markets): 70 tests. Thresholds were fixed after counting raw signals on screening days only
# (no trade simulated): every variant fires on 80 or more screening days.
MENU4 = [
    ("on_drift", {"t0": "01:00", "hold": 120}, INDEX),
    ("on_drift", {"t0": "17:00", "hold": 840}, INDEX),
    ("on_dip", {"k": 0.25}, INDEX),
    ("on_dip", {"k": 0.40}, INDEX),
    ("tom", {}, INDEX),
    ("opex", {}, INDEX),
    ("d_trend", {"n": 20}, ALL5),
    ("d_trend", {"n": 60}, ALL5),
    ("vix_spike", {"k": 0.05}, INDEX),
    ("vix_spike", {"k": 0.08}, INDEX),
    ("vix_div", {}, INDEX),
    ("yld_shock", {"k": 0.75}, INDEX),
    ("yld_shock", {"k": 1.25}, INDEX),
    ("wk_gap_fade", {}, ALL5),
    ("wk_gap_go", {}, ALL5),
    ("pair_rev", {"win": 60, "z": 2.0}, PAIR_SYMS),
    ("pair_rev", {"win": 120, "z": 2.0}, PAIR_SYMS),
]
CANDIDATES = [(s, dict(v), sym) for s, v, syms in MENU4 for sym in syms]
_OFFERED = {(r3._key(s, v), sym) for s, v, sym in CANDIDATES}
SETUP_NAMES = sorted(SETUPS4)

CLOCK_STOPS, CLOCK_FACTORS = (0.25, 0.50, 0.75), (0.5, 1.0, 1.5)


def clock_hold(setup: str, variant: dict) -> int | None:
    if SETUPS4[setup][3] is not None:
        return None
    return int(variant.get("hold", ON_HOLD))


def stage_a_exit(setup: str, variant: dict) -> dict:
    h = clock_hold(setup, variant)
    return dict(SETUPS4[setup][3]) if h is None else {"kind": "clock", "stop": CLOCK_STOP, "hold_min": h}


def exits_for(setup: str, variant: dict) -> list[dict]:
    """Stage C exits: the Round 3 list of 10, or for a clock setup 3 stops x 3 holding times (9)."""
    h = clock_hold(setup, variant)
    if h is None:
        return r3.MENU_EXITS3
    return [{"kind": "clock", "stop": s, "hold_min": int(round(h * f))} for s in CLOCK_STOPS for f in CLOCK_FACTORS]


def applicable(setup: str, variant: dict, sym: str) -> bool:
    return sym in SETUPS4[setup][4]


class _ClockExit:
    """Exit kind 'clock': leave at the first bar that opens `hold_min` minutes or more after the entry bar (by the
    clock, not by counting bars: overnight minutes without a trade have no bar)."""

    def exit_signal(self, i: int, pos: dict) -> bool:
        ex = self.p["exit"]
        if ex["kind"] != "clock":
            return super().exit_signal(i, pos)
        end = pos.setdefault("_end", int(self.bars.smin[pos["entry_i"]]) + int(ex["hold_min"]))
        return bool(self.bars.smin[i] + self.bars.bar_minutes >= end)


@register
class Composed4(_ClockExit, cp.Composed):
    """Round 4 component: one setup, no context filters, one exit."""
    name = "composed4"

    def _prepare(self, bars: Bars) -> None:
        p, ctx = self.p, cp.get_ctx(bars)
        if p["filters"]:
            raise ValueError("Round 4 components have no context filters")
        fn, _, window, _, _ = SETUPS4[p["setup"]]
        long, short = fn(ctx, p["setup_params"])
        ok = (ctx.m < ctx.session_len - self.LAST_ENTRY_BEFORE_CLOSE_MIN) & np.isfinite(ctx.adr) & (ctx.adr > 0)
        ok &= ctx.rth if window == "rth" else (bars.smin < session_minute(bars.instrument.rth_end))
        long, short = np.asarray(long, bool) & ok, np.asarray(short, bool) & ok
        k = p["delay_bars"]
        if k:
            same = np.r_[np.zeros(k, bool), bars.day[k:] == bars.day[:-k]]
            long = np.r_[np.zeros(k, bool), long[:-k]] & same & ok
            short = np.r_[np.zeros(k, bool), short[:-k]] & same & ok
        short &= ~long
        self.long_sig, self.short_sig, self.adr = long, short, ctx.adr
        self._cand = np.flatnonzero(long | short)


@register
class Replay4(_ClockExit, Strategy):
    """Fires at fixed bar indices with fixed sides, with any Round 4 exit. Used for the matched baselines."""
    name = "replay4"
    PARAMS = ("bars_idx", "sides", "exit")

    def _prepare(self, bars: Bars) -> None:
        self._cand = np.asarray(self.p["bars_idx"], dtype=np.int64)
        self._side = dict(zip(self._cand.tolist(), self.p["sides"]))
        self.adr = cp.get_ctx(bars).adr

    def candidates(self):
        return self._cand

    def on_bar(self, i: int):
        s = self._side.get(i)
        if s is None or not self._can_trade(i) or not (np.isfinite(self.adr[i]) and self.adr[i] > 0):
            return None
        ex, tick = self.p["exit"], self.instrument.tick_size
        stop_ticks = max(float(round(ex["stop"] * self.adr[i] / tick)), cp.MIN_STOP_TICKS)
        target = stop_ticks * ex["rr"] if ex["kind"] == "bracket" else None
        hold = int(ex["hold_min"] // self.bars.bar_minutes) if ex["kind"] == "time" else None
        return self._emit(i, Signal(side=int(s), qty=self.p["qty"], stop_ticks=stop_ticks, target_ticks=target,
                                    max_hold_bars=hold, tag="replay"))

    def exit_signal(self, i: int, pos: dict) -> bool:
        return super().exit_signal(i, pos) if self.p["exit"]["kind"] == "clock" else False


# ============================================================================ the Time Machine test, with one-sided baselines
ONE_SIDED_EVERY_DAY = 0.90         # a one-sided setup that fires on 90%+ of days has no "other days" to compare with


def _replay(run, sym, which, p, idx, sides):
    idx = np.asarray(idx, dtype=np.int64)
    idx, first = np.unique(idx, return_index=True)
    rp = {"qty": 1, "entry_start": "rth_start", "entry_end": "rth_end", "max_trades_per_day": p["max_trades_per_day"],
          "bars_idx": idx.tolist(), "sides": np.asarray(sides)[first].tolist(), "exit": p["exit"]}
    return run.bt(sym, which, rp, strategy="replay4")


def time_machine(run, sym: str, p: dict, which: str = "screen", keep: set | None = None) -> tuple[pd.DataFrame, dict]:
    """The setup's trades and their lift over matched random baselines (`baseline_seeds` draws each).

    Two-sided setup: the same entry bars with the direction drawn at random (as in Rounds 1 to 3).
    One-sided setup (every trade the same direction): random direction would only measure the market's drift, so the
    baselines keep the direction and move the TIMING:
      * random minute: the same days, the entry minute drawn at random from the minutes the setup could use;
      * random day: the same clock minute on days drawn at random (only if the setup fires on under 90% of days).
    The reported z is the LOWER of the two: the setup must beat simply being long at other times and on other days."""
    d = run.data(sym)
    bars, inst = d[which], run.instruments[sym]
    full = run.bt(sym, which, p)
    sel = (lambda t: t) if keep is None else (lambda t: t[t["trading_day"].isin(keep)].reset_index(drop=True))
    tr = sel(full)
    out = {"base_gross_exp": None, "lift": None, "z": None, "base_target_first": None, "baseline": None}
    if len(tr) < 20:
        return tr, out
    idx = bars.index.get_indexer(pd.DatetimeIndex(full["signal_time"]))
    side = full["side"].to_numpy()
    p_long = float((side > 0).mean())
    n_seeds = int(run.rules["baseline_seeds"])
    se = float(tr["gross_pnl"].std(ddof=1) / np.sqrt(len(tr)))
    ge = float(tr["gross_pnl"].mean())

    def measure(draw):
        m, tf = [], []
        for seed in range(n_seeds):
            got = draw(np.random.default_rng([seed, len(idx)]))
            b = sel(_replay(run, sym, which, p, *got)) if len(got[0]) else full.iloc[:0]
            m.append(float(b["gross_pnl"].mean()) if len(b) else 0.0)
            tf.append(float((b["exit_reason"] == "target").mean()) if len(b) else 0.0)
        bm, bsd = float(np.mean(m)), float(np.std(m, ddof=1))
        return {"base_gross_exp": bm, "lift": ge - bm, "z": (ge - bm) / max(np.hypot(se, bsd), 1e-9), "base_target_first": float(np.mean(tf))}

    if 0.0 < p_long < 1.0:
        res = {"random_direction": measure(lambda rng: (idx, np.where(rng.random(len(idx)) < p_long, 1, -1)))}
    else:
        key = bars.day.astype(np.int64) * 1440 + bars.smin
        sday, ssmin = bars.day[idx].astype(np.int64), bars.smin[idx].astype(np.int64)
        r0, r1 = session_minute(inst.rth_start), session_minute(inst.rth_end)
        h = p["exit"]["hold_min"] if p["exit"]["kind"] == "clock" else None
        window = SETUPS4[p["setup"]][2] if p.get("setup") in SETUPS4 else "rth"
        lo = r0 if window == "rth" else 0
        hi = (r1 - int(h) - 2) if h is not None else (r1 - cp.Composed.LAST_ENTRY_BEFORE_CLOSE_MIN - 1)
        udays = np.unique(bars.day).astype(np.int64)

        def at(days, smins):
            j = np.searchsorted(key, days * 1440 + smins, side="left")
            ok = j < len(key)
            ok[ok] &= (bars.day[j[ok]] == days[ok]) & (bars.smin[j[ok]] - smins[ok] < 15)
            return j[ok], side[: int(ok.sum())]

        res = {"random_minute": measure(lambda rng: at(sday, rng.integers(lo, max(hi, lo) + 1, len(idx))))}
        if len(np.unique(sday)) < ONE_SIDED_EVERY_DAY * len(udays) and len(idx) <= len(udays):
            res["random_day"] = measure(lambda rng: at(rng.choice(udays, size=len(idx), replace=False), ssmin))
    worst = min(res.values(), key=lambda r: r["z"])
    out.update(worst, p_long=p_long, baseline={k: {"z": v["z"], "lift": v["lift"], "base_gross_exp": v["base_gross_exp"]} for k, v in res.items()})
    return tr, out


# ============================================================================ the menu object
class Menu4(r3.Menu3):
    name, strategy = "round4", "composed4"
    exits = r3.MENU_EXITS3
    time_machine = staticmethod(time_machine)
    applicable = staticmethod(applicable)

    def stage_a(self, sym: str) -> list[tuple[str, dict]]:
        return [("new4", self.spec(s, v)) for s, v, m in CANDIDATES if m == sym]

    def family(self, setup: str) -> str:
        return "round4"

    def offered(self, setup: str, params: dict, sym: str) -> bool:
        return (r3._key(setup, params), sym) in _OFFERED

    def spec(self, setup, setup_params, filters=(), exit_=None, delay_bars=0) -> dict:
        if filters:
            raise ValueError("Round 4 components have no context filters")
        return {"qty": 1, "entry_start": "rth_start", "entry_end": "rth_end", "max_trades_per_day": SETUPS4[setup][1],
                "setup": setup, "setup_params": dict(setup_params), "filters": [],
                "exit": dict(exit_ or stage_a_exit(setup, setup_params)), "delay_bars": int(delay_bars)}

    def exits_for(self, setup: str, params: dict) -> list[dict]:
        return exits_for(setup, params)

    def neighbours_for(self, setup: str, params: dict, k: int) -> list[int]:
        if clock_hold(setup, params) is None:
            return r3.Menu3.exit_neighbours(self, k)
        n = len(CLOCK_FACTORS)
        si, fi = divmod(k, n)
        return [a * n + b for a in range(len(CLOCK_STOPS)) for b in range(n) if abs(a - si) + abs(b - fi) == 1]

    def prepare(self, run) -> None:
        real = [s for s in run.cfg["instruments"] if s not in PAIRS]
        cp.CROSS.clear()
        for s in run.index_group:
            cp.CROSS[s] = cp.session_move(run.data(s)["research"])
        r2.set_cross({s: r2.cross_frame(run.data(s)["research"]) for s in real})
        last = max(int(run.data(s)["research_days"][-1]) for s in real)
        if run.source == "synthetic":
            first = min(int(run.data(s)["research_days"][0]) for s in real)
            ext.set_override(ext.synthetic(np.array([first, last]), seed=4))
        ext.set_cutoff(last)                      # nothing dated after the last research day is ever read


MENU = Menu4()
