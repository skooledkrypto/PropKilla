"""Tests for Round 4: the new setups are causal and enter where the rules say, outside data is only used after its
date, clock exits follow the clock, a pair is priced and costed as both legs, and the menu is the registered one."""
import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from config.loader import load_costs, load_instruments
from data import external as ext
from data.synthetic import generate_bars
from research import compose as cp
from research import round2 as r2
from research import round3 as r3
from research import round4 as r4
from research.backtest.bars import Bars
from research.backtest.engine import EngineConfig, run_backtest
from research.strategies import build_strategy

N_DAYS, CUT = 120, 80


@pytest.fixture(scope="module")
def world():
    insts = load_instruments()
    bars = {s: Bars.from_df(generate_bars(insts[s], date(2024, 1, 2), N_DAYS, seed=5 + i), insts[s]) for i, s in enumerate(r4.ALL5)}
    for name in r4.PAIRS:
        insts[name] = r4.pair_instrument(name, insts)
        bars[name] = r4.pair_bars(name, bars, insts)
    days = bars["MES"].unique_days()
    ext.set_cutoff(None)
    ext.set_override(ext.synthetic(np.array([days[0], days[-1]]), seed=1))
    yield insts, bars
    ext.set_override(None)


def _costs(insts, sym):
    if sym in r4.PAIRS:
        return r4.pair_costs(sym, insts, {s: load_costs(s) for s in r4.ALL5})
    return load_costs(sym)


def _run(bars, insts, sym, p, strategy="composed4"):
    return run_backtest(bars, build_strategy(strategy, p, insts[sym]), _costs(insts, sym), EngineConfig(flatten_time=insts[sym].rth_end)).trades


def test_menu_is_the_registered_one():
    assert len(r4.CANDIDATES) == 70
    assert len({(s, json.dumps(v, sort_keys=True), m) for s, v, m in r4.CANDIDATES}) == 70
    old = set(cp.SETUPS) | set(r2.SETUPS2) | set(r3.NEW_SETUPS)
    assert not (set(r4.SETUPS4) & old), "a Round 4 setup re-uses the name of a setup from an earlier round"
    assert all(len(r4.exits_for(s, v)) in (9, 10) for s, v, _ in r4.CANDIDATES)


@pytest.mark.parametrize("setup", r4.SETUP_NAMES)
def test_round4_setups_are_causal(setup, world):
    """Trades on the first 80 days must not change when later days (bars and outside data) are removed."""
    insts, bars = world
    n_total = 0
    for sym, variant in sorted({(m, json.dumps(v, sort_keys=True)) for s, v, m in r4.CANDIDATES if s == setup})[:3]:
        variant = json.loads(variant)
        b, days = bars[sym], bars[sym].unique_days()
        p = r4.MENU.spec(setup, variant)
        full = _run(b, insts, sym, p)
        cut_bars = b.slice_days(days[:CUT])
        ext.set_cutoff(int(days[CUT - 1]))
        try:
            part = _run(cut_bars, insts, sym, p)
        finally:
            ext.set_cutoff(None)
        cut = full[full["trading_day"].isin(days[:CUT])].reset_index(drop=True)
        pd.testing.assert_frame_equal(cut.drop(columns="trade_id"), part.drop(columns="trade_id"), check_dtype=False)
        n_total += len(full)
    if not setup.startswith("wk_gap"):          # the synthetic bars reopen at the last close: no weekly gap to trade
        assert n_total > 0, "the setup never traded on the synthetic sample, so the test proved nothing"


def test_outside_data_is_only_used_after_its_date():
    s = pd.Series([1.0, 2.0, 3.0], index=[100, 101, 104])
    out = ext.asof(s, np.array([100, 101, 102, 104, 105]))
    assert np.isnan(out.iloc[0]) and out.tolist()[1:] == [1.0, 2.0, 2.0, 3.0]
    ext.set_override({"vix": s})
    ext.set_cutoff(101)
    try:
        assert ext.series("vix").index.max() == 101
    finally:
        ext.set_override(None)
        ext.set_cutoff(None)


def test_calendar_rules():
    o = lambda y, m, d: date(y, m, d).toordinal()
    assert r4.is_tom(o(2024, 1, 31)) and r4.is_tom(o(2024, 2, 1)) and r4.is_tom(o(2024, 2, 5))       # last weekday, 1st and 3rd weekday
    assert not r4.is_tom(o(2024, 2, 6)) and not r4.is_tom(o(2024, 1, 30))
    assert r4.is_tom(o(2024, 5, 31)) and r4.is_tom(o(2024, 6, 3))                                    # 1 June 2024 is a Saturday
    assert r4.is_opex_week(o(2024, 3, 11)) and r4.is_opex_week(o(2024, 3, 15)) and not r4.is_opex_week(o(2024, 3, 18))


def test_week_gap_only_on_the_first_bar_of_a_week(world):
    insts, bars = world
    ctx = cp.get_ctx(bars["MES"])
    g = r4._week_gap(ctx)
    at = np.flatnonzero(np.isfinite(g))
    assert len(at) >= N_DAYS // 5 - 3
    mondays = {int(d) - date.fromordinal(int(d)).weekday() for d in ctx.bars.day[at]}
    assert len(mondays) == len(at), "more than one weekly-gap bar in the same week"


def test_new_setups_enter_where_the_rules_say(world):
    insts, bars = world
    ct = lambda s: s.dt.tz_convert("America/Chicago")
    tr = _run(bars["MES"], insts, "MES", r4.MENU.spec("on_drift", {"t0": "01:00", "hold": 120}))
    assert len(tr) > 50 and (tr["side"] == 1).all()
    t_in, t_out = ct(tr["entry_time"]), ct(tr["exit_time"])
    assert ((t_in.dt.hour == 1) & (t_in.dt.minute <= 16)).all()
    held = (t_out - t_in).dt.total_seconds() / 60
    clock = tr["exit_reason"] == "signal"
    assert clock.sum() > 40 and held[clock].between(118, 135).all(), "a clock exit did not leave about 120 minutes after the entry"
    assert set(tr["exit_reason"]) <= {"signal", "stop", "stop_gap"}

    tr = _run(bars["MES"], insts, "MES", r4.MENU.spec("tom", {}))
    assert len(tr) and all(r4.is_tom(int(d)) for d in tr["trading_day"]) and (tr["side"] == 1).all()
    t_in = ct(tr["entry_time"])
    assert ((t_in.dt.hour == 8) & (t_in.dt.minute == 31)).all()

    tr = _run(bars["MNQ"], insts, "MNQ", r4.MENU.spec("d_trend", {"n": 20}))
    d = r3._dly(cp.get_ctx(bars["MNQ"]))["close"]
    mom = (d - d.shift(20)).shift(1)
    assert len(tr) > 50 and (np.sign(mom.reindex(tr["trading_day"]).to_numpy()) == tr["side"].to_numpy()).all()


def test_pair_is_both_legs(world):
    insts, bars = world
    a, qa, b, qb = r4.PAIRS["MNQ_MES"]
    pb, A, B = bars["MNQ_MES"], bars["MNQ"], bars["MES"]
    t = pb.index[1000]
    ia, ib = A.index.get_loc(t), B.index.get_loc(t)
    want = qa * insts[a].point_value * A.close[ia] - qb * insts[b].point_value * B.close[ib] + r4.PAIR_OFFSET
    assert pb.close[1000] == pytest.approx(want)
    assert (pb.high >= np.maximum(pb.open, pb.close) - 1e-9).all() and (pb.low <= np.minimum(pb.open, pb.close) + 1e-9).all()
    c = r4.pair_costs("MNQ_MES", insts, {s: load_costs(s) for s in r4.ALL5})
    assert c.commission_per_contract_round_turn == pytest.approx(1.5 * 5)
    slip_usd = c.slippage_ticks_per_side * insts["MNQ_MES"].tick_value
    assert slip_usd == pytest.approx(2 * 0.50 + 3 * 1.25)          # one tick on every contract of both legs
    tr = _run(pb, insts, "MNQ_MES", r4.MENU.spec("pair_rev", {"win": 60, "z": 2.0}))
    assert len(tr) > 20 and (tr["commission"] == 7.5).all()


def test_clock_exit_neighbours_form_a_grid():
    nb = r4.MENU.neighbours_for("on_drift", {"t0": "01:00", "hold": 120}, 4)       # the middle of the 3 x 3 grid
    assert sorted(nb) == [1, 3, 5, 7]
    assert sorted(r4.MENU.neighbours_for("on_dip", {"k": 0.25}, 0)) == [1, 3]
    ex = r4.exits_for("on_drift", {"t0": "17:00", "hold": 840})
    assert [e["hold_min"] for e in ex[:3]] == [420, 840, 1260] and {e["stop"] for e in ex} == {0.25, 0.5, 0.75}
