"""Round 3, Track A menu (Connor's instruction of 2026-12-06): a book of LOW-FREQUENCY components.

Pre-registered in research/IDEA_BANK_ROUND3.md BEFORE any result. That file is the description; this module is the
code. The activity gate (1 trade a day) now applies to the BOOK, so a component may trade a few times a week.

Two kinds of candidate:
  (a) setups from Rounds 1 and 2 that were dropped BEFORE testing only because of the activity floor. The exact
      (setup, variant, market) triples below were read from the two Stage A files (`precheck_dropped` rows) and
      from the Round 1 and Round 2 "dropped before testing" lists. Nothing that was tested is in here.
  (b) new selective setups, conditioned on DAILY information (streaks, daily volume, multi-day and weekly levels).

Everything is causal: a value used on bar i is known at the close of bar i (the engine fills at the open of
bar i+1). Daily values used on a day are complete before that day's regular session opens.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from config.loader import resolve
from research import compose as cp
from research import round2 as r2
from research.backtest.bars import Bars, session_minute
from research.strategies.base import register

INDEX, ALL5 = r2.INDEX, r2.ALL5


# ============================================================================ daily helpers (regular session only)
def _dly(ctx) -> pd.DataFrame:
    """One row per trading day from regular-session bars: open, high, low, close, volume. Cached on the context."""
    if "_dly3" not in ctx.__dict__:
        b, rth = ctx.bars, ctx.rth
        g = pd.DataFrame({"day": b.day[rth], "o": b.open[rth], "h": b.high[rth], "l": b.low[rth], "c": b.close[rth],
                          "v": b.volume[rth]}).groupby("day")
        d = pd.DataFrame({"open": g["o"].first(), "high": g["h"].max(), "low": g["l"].min(), "close": g["c"].last(),
                          "vol": g["v"].sum()})
        ctx.__dict__["_dly3"] = d.reindex(np.unique(b.day))
    return ctx.__dict__["_dly3"]


def _open_bar(ctx) -> np.ndarray:
    """The first bar of the regular session: a decision made at its close is filled one minute after the open."""
    return ctx.m == 0


# ============================================================================ (b) new selective setups
def s_streak_rev(ctx, p):
    """Daily streak reversal: `n` lower regular-session closes in a row -> long from the open, `n` higher closes in
    a row -> short from the open. (Short-term reversal of index returns after one-sided runs.)"""
    d, n = _dly(ctx), p["n"]
    dc = d["close"].diff()
    down = ((dc < 0).astype(float).rolling(n).sum() == n).shift(1, fill_value=False)
    up = ((dc > 0).astype(float).rolling(n).sum() == n).shift(1, fill_value=False)
    at = _open_bar(ctx)
    return at & (r2._per_bar(ctx, down.astype(float)) > 0), at & (r2._per_bar(ctx, up.astype(float)) > 0)


def s_d_a12(ctx, p):
    """Vibe-Trading alpha101 #12 on DAILY bars, made selective: sign(delta(volume, 1)) * (-1 * delta(close, 1)).
    Only after a day whose close-to-close move was at least `k` ADR. Volume up -> fade yesterday's move, volume
    down -> follow it. Entered from today's open."""
    d = _dly(ctx)
    dc, dv = d["close"].diff(), d["vol"].diff()
    big = (dc.abs() / r2.ctx_adr_daily(ctx).reindex(d.index)) >= p["k"]
    x = (np.sign(dv) * -np.sign(dc)).where(big, 0.0).shift(1)
    v = r2._per_bar(ctx, x)
    at = _open_bar(ctx)
    with np.errstate(invalid="ignore"):
        return at & (v > 0), at & (v < 0)


def _inside(ctx, hi: np.ndarray, lo: np.ndarray) -> np.ndarray:
    with np.errstate(invalid="ignore"):
        return (ctx.rth_open <= hi) & (ctx.rth_open >= lo)


def s_pwh_break(ctx, p):
    """Prior-WEEK high/low breakout: the session opened inside last week's regular-session range and a 1-minute
    bar closes beyond it: go with the break."""
    d = _dly(ctx)
    wk = pd.Series([int(x) - date.fromordinal(int(x)).weekday() for x in d.index], index=d.index)   # Monday of the week
    w = pd.DataFrame({"hi": d["high"].groupby(wk).max(), "lo": d["low"].groupby(wk).min()}).shift(1)   # the previous week in the data
    hi, lo = r2._per_bar(ctx, wk.map(w["hi"])), r2._per_bar(ctx, wk.map(w["lo"]))
    c, ok = ctx.bars.close, _inside(ctx, hi, lo)
    with np.errstate(invalid="ignore"):
        return ok & (c > hi), ok & (c < lo)


def s_nday_break(ctx, p):
    """Multi-day channel breakout: the session opened inside the range of the previous `n` regular sessions and a
    1-minute bar closes beyond it: go with the break. (Donchian channel on daily highs and lows.)"""
    d, n = _dly(ctx), p["n"]
    hi = r2._per_bar(ctx, d["high"].rolling(n).max().shift(1))
    lo = r2._per_bar(ctx, d["low"].rolling(n).min().shift(1))
    c, ok = ctx.bars.close, _inside(ctx, hi, lo)
    with np.errstate(invalid="ignore"):
        return ok & (c > hi), ok & (c < lo)


_EIA_STD: set[int] = set()
EIA_RELEASE, EIA_MIN_MOVE = "09:30", 0.05        # 10:30 New York time on a standard Wednesday; move threshold in ADR


def eia_standard_days() -> set[int]:
    """EIA petroleum report days on the normal Wednesday schedule (rows marked EIA; EIA_moved weeks are left out
    because their release time could not be verified)."""
    if not _EIA_STD:
        df = pd.read_csv(resolve("config/events/eia.csv"), comment="#")
        _EIA_STD.update(date.fromisoformat(str(d)).toordinal() for d in df.loc[df["event"] == "EIA", "date"])
    return _EIA_STD


def s_eia_mom(ctx, p):
    """MCL after the weekly EIA petroleum report (09:30 CT on standard Wednesdays): `w` minutes after the release,
    if price has moved at least 0.05 ADR from the last close before it, follow the move. The entry is after the
    release, so no position is held through it."""
    b, t0, w = ctx.bars, session_minute(EIA_RELEASE), p["w"]
    days = eia_standard_days()
    on = np.isin(b.day, np.fromiter(days, dtype=np.int64, count=len(days)))
    ref = pd.Series(np.where(b.smin == t0 - 1, b.close, np.nan)).groupby(b.day).ffill().to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        mv = np.where(on & (b.smin == t0 + w - 1), (b.close - ref) / ctx.adr, np.nan)
        return mv >= EIA_MIN_MOVE, mv <= -EIA_MIN_MOVE


# ============================================================================ the pre-registered Round 3 menu
SWING = dict(cp.STAGE_A_EXIT)                                # stop 0.25 ADR, equal target (Rounds 1 and 2)
FAST = dict(r2.FAST)                                         # stop 0.10 ADR, equal target (x_leader, as in Round 2)
DAY = {"kind": "bracket", "stop": 0.50, "rr": 1.0}           # ideas entered at the open and held for hours

# (a) Round 1 setups whose signal fired on fewer than 60% of days: dropped by the pre-check, never run.
R1_DROPPED = [
    ("vwap_pullback", {"trend_min": 90}, ("MES", "M2K", "MYM", "MCL", "MNQ")),
    ("vwap_pullback", {"trend_min": 60}, ("MYM", "MNQ")),
    ("gap_fade", {"gap": 0.25}, ("MES", "M2K", "MYM", "MNQ")),
    ("gap_go", {"gap": 0.25}, ("MES", "M2K", "MYM", "MNQ")),
    ("pdh_break", {}, ("MES", "M2K", "MYM", "MCL", "MNQ")),
    ("nr_break", {"box_min": 30, "k": 0.12}, ("MES", "MCL")),
    ("nr_break", {"box_min": 60, "k": 0.18}, ("MES", "MYM", "MCL", "MNQ")),
    ("open_drive", {"k": 0.08}, ("MES", "MCL", "MNQ")),
    ("open_drive", {"k": 0.12}, ("MES", "M2K", "MYM", "MCL", "MNQ")),
    ("climax_fade", {"k": 4.0}, ("MES", "MNQ")),
    ("clv_pressure", {"win": 60}, ("MES", "M2K", "MYM", "MCL", "MNQ")),
    ("wick_reject", {"n": 24, "wick": 0.6}, ("MES", "M2K", "MCL", "MNQ")),
    ("burst_go", {"k": 2.5}, ("MES", "M2K", "MYM", "MCL", "MNQ")),
    ("burst_go", {"k": 3.0}, ("MES", "M2K", "MYM", "MCL", "MNQ")),
    ("orb_vol", {"vol_x": 1.5}, ("M2K", "MYM", "MNQ")),
    ("vwap_rev", {"z": 2.5}, ("M2K",)),
]
# (a) Round 1 variants dropped before Stage A "by construction" (compose.STRUCTURAL_DROPS): never run on any market.
R1_STRUCTURAL = [
    ("gap_fade", {"gap": 0.5}, ALL5), ("gap_go", {"gap": 0.5}, ALL5),
    ("extreme_fade", {"k": 0.75}, ALL5), ("extreme_fade", {"k": 1.0}, ALL5),
]
# (a) Round 2 setups whose signal fired less than once a day: dropped by the pre-check, never run.
R2_DROPPED = [
    ("x_leader", {"leader": "MNQ", "k": 1}, ("MES",)),
    ("x_leader", {"leader": "MNQ", "k": 3}, ("MES",)),
    ("x_leader", {"leader": "MES", "k": 1}, ("M2K", "MYM", "MNQ")),
    ("x_leader", {"leader": "MES", "k": 3}, ("M2K", "MYM", "MNQ")),
    ("x_div_fade", {"near": 0.05}, ("MES", "MYM", "MNQ")),
    ("x_div_fade", {"near": 0.10}, ("MES", "M2K", "MYM", "MNQ")),
    ("xs_mom", {"look": 90}, ("MES",)),
    ("xs_rev", {"look": 90}, ("MES",)),
    ("xs_voladj", {"look": 60}, ("MES",)),
    ("xs_voladj", {"look": 120}, ("MES",)),
    ("noise_break", {"mult": 1.5}, ("MES", "M2K", "MYM", "MCL", "MNQ")),
]
# (a) Round 2 idea dropped before testing for activity only (one report a week), and (b) the new setups.
NEW = [
    ("eia_mom", {"w": 5}, ("MCL",)), ("eia_mom", {"w": 15}, ("MCL",)),
    ("streak_rev", {"n": 3}, INDEX), ("streak_rev", {"n": 4}, INDEX),
    ("d_a12", {"k": 0.5}, ALL5), ("d_a12", {"k": 0.75}, ALL5),
    ("pwh_break", {}, ALL5),
    ("nday_break", {"n": 10}, ALL5), ("nday_break", {"n": 20}, ALL5),
]
# new setup -> (function, max trades per day, entry window, Stage A exit, markets the rule makes sense on)
NEW_SETUPS = {
    "eia_mom": (s_eia_mom, 1, "rth", SWING, ("MCL",)),
    "streak_rev": (s_streak_rev, 1, "rth", DAY, INDEX),
    "d_a12": (s_d_a12, 1, "rth", DAY, ALL5),
    "pwh_break": (s_pwh_break, 1, "rth", SWING, ALL5),
    "nday_break": (s_nday_break, 1, "rth", SWING, ALL5),
}
SOURCE = {"r1": "Round 1, dropped by the activity pre-check", "r1s": "Round 1, dropped by construction (activity)",
          "r2": "Round 2, dropped by the activity pre-check", "new": "new in Round 3"}


def _setup_def(name: str):
    """(function, max trades per day, entry window, Stage A exit, markets) for any Round 3 setup name."""
    if name in NEW_SETUPS:
        return NEW_SETUPS[name]
    if name in cp.MENU_SETUPS:
        return cp.SETUPS[name], cp.MENU_SETUPS[name][1], "rth", SWING, ALL5
    fn, _, mx, _, insts, window, ex = r2.SETUPS2[name]
    return fn, mx, window, dict(ex), insts


def _key(setup: str, variant: dict) -> tuple:
    return setup, tuple(sorted(variant.items()))


# every pre-registered Stage A test: (source, setup, variant, market)
CANDIDATES = [(src, s, dict(v), sym) for src, block in (("r1", R1_DROPPED), ("r1s", R1_STRUCTURAL), ("r2", R2_DROPPED), ("new", NEW))
              for s, v, syms in block for sym in syms]
_OFFERED = {(_key(s, v), sym) for _, s, v, sym in CANDIDATES}
SETUP_NAMES = sorted({s for _, s, _, _ in CANDIDATES})

# exits for a component that survives Stage A: 10, on a grid so that each has neighbours
R3_BR_STOPS, R3_BR_RRS, R3_SESS_STOPS, R3_HOLDS = (0.25, 0.50), (1.0, 2.0), (0.25, 0.50, 0.75), (30, 60, 120)
MENU_EXITS3 = ([{"kind": "bracket", "stop": s, "rr": rr} for s in R3_BR_STOPS for rr in R3_BR_RRS]
               + [{"kind": "session", "stop": s} for s in R3_SESS_STOPS]
               + [{"kind": "time", "stop": 0.25, "hold_min": hm} for hm in R3_HOLDS])


def applicable(setup: str, variant: dict, sym: str) -> bool:
    """Could this rule be run on this market at all (used for the related-market stress test, not for trials)."""
    return sym in _setup_def(setup)[4] and variant.get("leader") != sym


@register
class Composed3(cp.Composed):
    """Round 3 component: one setup (from Round 1, Round 2 or the new list), no context filters, one exit."""
    name = "composed3"

    def _prepare(self, bars: Bars) -> None:
        p, ctx = self.p, cp.get_ctx(bars)
        if p["filters"]:
            raise ValueError("Round 3 components have no context filters")
        fn, _, window, _, _ = _setup_def(p["setup"])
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


class Menu3(r2.Menu2):
    """The Round 3 menu as the funnel's Run object sees it (cross-market data handling comes from Round 2)."""
    name, strategy = "round3", "composed3"
    exits = MENU_EXITS3

    def stage_a(self, sym: str) -> list[tuple[str, dict]]:
        return [(src, self.spec(s, v)) for src, s, v, m in CANDIDATES if m == sym]

    def family(self, setup: str) -> str:
        return "trackA"

    def offered(self, setup: str, params: dict, sym: str) -> bool:
        return (_key(setup, params), sym) in _OFFERED

    def spec(self, setup, setup_params, filters=(), exit_=None, delay_bars=0) -> dict:
        if filters:
            raise ValueError("Round 3 components have no context filters")
        _, mx, _, ex, _ = _setup_def(setup)
        return {"qty": 1, "entry_start": "rth_start", "entry_end": "rth_end", "max_trades_per_day": mx, "setup": setup,
                "setup_params": dict(setup_params), "filters": [], "exit": dict(exit_ or ex), "delay_bars": int(delay_bars)}

    def filters(self, sym, index_symbols) -> list:
        return []

    def exit_neighbours(self, k: int) -> list[int]:
        ex, out = MENU_EXITS3[k], []
        for j, o in enumerate(MENU_EXITS3):
            if j == k or o["kind"] != ex["kind"]:
                continue
            if ex["kind"] == "bracket":
                d = abs(R3_BR_STOPS.index(o["stop"]) - R3_BR_STOPS.index(ex["stop"])) + abs(R3_BR_RRS.index(o["rr"]) - R3_BR_RRS.index(ex["rr"]))
            elif ex["kind"] == "session":
                d = abs(R3_SESS_STOPS.index(o["stop"]) - R3_SESS_STOPS.index(ex["stop"]))
            else:
                d = abs(R3_HOLDS.index(o["hold_min"]) - R3_HOLDS.index(ex["hold_min"]))
            if d == 1:
                out.append(j)
        return out

    def prepare(self, run) -> None:
        cp.CROSS.clear()
        for s in run.index_group:
            cp.CROSS[s] = cp.session_move(run.data(s)["research"])
        r2.set_cross({s: r2.cross_frame(run.data(s)["research"]) for s in run.cfg["instruments"]})


MENU = Menu3()
