"""Tests for Round 3 Track A: the menu is causal and only holds never-tested candidates; the book combines
overlapping trades conservatively and enforces the combined position limit."""
import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from config.loader import load_costs, load_instruments, load_yaml, resolve
from data.synthetic import generate_bars
from research import book as bk
from research import round2 as r2
from research import round3 as r3
from research.backtest.bars import Bars
from research.backtest.engine import EngineConfig, run_backtest
from research.strategies import build_strategy

N_DAYS, CUT = 90, 60


@pytest.fixture(scope="module")
def world():
    insts = load_instruments()
    bars = {s: Bars.from_df(generate_bars(insts[s], date(2024, 1, 2), N_DAYS, seed=3 + i), insts[s]) for i, s in enumerate(r3.ALL5)}
    keep = dict(r2.XD)
    r2.set_cross({s: r2.cross_frame(b) for s, b in bars.items()})
    yield insts, bars
    r2.set_cross(keep)


def _run(bars, inst, p):
    return run_backtest(bars, build_strategy("composed3", p, inst), load_costs(inst.symbol), EngineConfig(flatten_time=inst.rth_end)).trades


@pytest.mark.parametrize("setup", r3.SETUP_NAMES)
def test_round3_setups_are_causal(setup, world):
    """Trades on the first 60 days must not change when the later days are removed from this market's bars and
    from every other market's series."""
    insts, bars = world
    n_total = 0
    for sym, variant in sorted({(m, json.dumps(v, sort_keys=True)) for _, s, v, m in r3.CANDIDATES if s == setup})[:4]:
        variant = json.loads(variant)
        b, days = bars[sym], bars[sym].unique_days()
        p = r3.MENU.spec(setup, variant, (), {"kind": "session", "stop": 0.5})
        full = _run(b, insts[sym], p)
        cut_bars = b.slice_days(days[:CUT])
        with r2.cross_cut(cut_bars.index[-1]):
            part = _run(cut_bars, insts[sym], p)
        cut = full[full["trading_day"].isin(days[:CUT])].reset_index(drop=True)
        pd.testing.assert_frame_equal(cut.drop(columns="trade_id"), part.drop(columns="trade_id"), check_dtype=False)
        n_total += len(full)
    if setup in r3.NEW_SETUPS:
        assert n_total > 0, "a new setup never traded on the synthetic sample, so the test proved nothing"


def test_new_setups_enter_where_the_rules_say(world):
    insts, bars = world
    ct = lambda s: s.dt.tz_convert("America/Chicago")
    tr = _run(bars["MES"], insts["MES"], r3.MENU.spec("streak_rev", {"n": 3}))
    t = ct(tr["signal_time"])
    assert len(tr) and ((t.dt.hour == 8) & (t.dt.minute == 30)).all()                 # decided on the first bar of the session
    tr = _run(bars["MCL"], insts["MCL"], r3.MENU.spec("eia_mom", {"w": 5}))
    t = ct(tr["signal_time"])
    assert len(tr) and ((t.dt.hour == 9) & (t.dt.minute == 34)).all() and (t.dt.day_of_week == 2).all()   # 5 minutes after 09:30 on Wednesdays
    assert set(tr["trading_day"]) <= r3.eia_standard_days()
    # the streak rule: a long needs 3 lower regular-session closes before it
    d = r3._dly(r3.cp.get_ctx(bars["MES"]))["close"]
    tr = _run(bars["MES"], insts["MES"], r3.MENU.spec("streak_rev", {"n": 3}))
    for day, side in zip(tr["trading_day"], tr["side"]):
        prev = d[d.index < day].dropna().iloc[-4:].diff().dropna()
        assert (prev < 0).all() if side > 0 else (prev > 0).all()


def test_round3_registration_only_never_tested_candidates_and_caps():
    cfg, th = load_yaml("config/round3.yaml"), load_yaml("config/thresholds.yaml")
    assert len(r3.CANDIDATES) == 138 == cfg["stage_caps"]["A"]
    assert len({(s, json.dumps(v, sort_keys=True), m) for _, s, v, m in r3.CANDIDATES}) == 138
    assert cfg["trial_budget"] == 250 and sum(cfg["stage_caps"].values()) == 210 <= 250
    assert cfg["stage_caps"]["C"] == cfg["rules"]["a_max_advance"] * len(r3.MENU_EXITS3) == 60
    assert cfg["rules"]["a_max_advance"] == cfg["rules"]["book_max_components"] == 6
    assert cfg["prop_sim"]["horizon_days"] == th["max_eval_days"] == 39 and cfg["prop_sim"]["funded_horizon_days"] == 60
    assert cfg["split"] == {"screen": 0.40, "validate": 0.40, "holdout": 0.20}
    assert th["min_trades_per_day"] == 1.0 and th["min_mc_pass_rate"] == 0.60 and th["min_deflated_sharpe_prob"] == 0.95
    assert len(r3.MENU_EXITS3) == 10 and all(r3.MENU.exit_neighbours(k) for k in range(10))
    # nothing that was TESTED in Round 1 or Round 2 is a Round 3 candidate; every (a) candidate was a pre-check drop
    tested, dropped = set(), set()
    for f in ("research/runs/2026-12-05/stage_A.json", "research/runs/2026-12-06-round2/stage_A.json"):
        for r in json.loads(resolve(f).read_text(encoding="utf-8")):
            (dropped if r["precheck_dropped"] else tested).add((r["setup"], json.dumps(r["setup_params"], sort_keys=True), r["instrument"]))
    cand = {(s, json.dumps(v, sort_keys=True), m): src for src, s, v, m in r3.CANDIDATES}
    assert not set(cand) & tested
    assert {k for k, src in cand.items() if src in ("r1", "r2")} == dropped
    text = open("research/IDEA_BANK_ROUND3.md", encoding="utf-8").read()
    assert all(f"`{s}`" in text for s in r3.SETUP_NAMES) and "138" in text and "250" in text


def _t(day, t0, t1, size, net, mae, dd, risk=100.0):
    base = pd.Timestamp("2024-03-01 14:30", tz="UTC")
    return {"trading_day": day, "entry_time": base + pd.Timedelta(minutes=t0), "exit_time": base + pd.Timedelta(minutes=t1),
            "size": size, "gross_pnl": net + size, "commission": float(size), "net_pnl": net, "mae_usd": mae, "mfe_usd": abs(net),
            "intra_dd_usd": dd, "intra_ru_usd": 0.0, "stop_risk_usd": risk, "component": "x"}


def test_book_merges_overlapping_trades_with_summed_excursions():
    tr = pd.DataFrame([_t(1, 0, 30, 10, 50.0, -80.0, 90.0), _t(1, 10, 20, 5, -40.0, -60.0, 70.0), _t(1, 40, 50, 3, 10.0, -5.0, 6.0)])
    cl, taken, info = bk.combine(tr, limit=50)
    assert len(cl) == 2 and info["clusters"] == 2 and info["overlapping_trades"] == 2 and len(taken) == 3
    a = cl.iloc[0]
    assert a["n_trades"] == 2 and a["qty"] == 15 and a["net_pnl"] == 10.0
    assert a["mae_usd"] == -140.0 and a["intra_dd_usd"] == 160.0       # worst case: both at their worst together
    assert a["hold_seconds"] == 30 * 60
    assert cl.iloc[1]["n_trades"] == 1 and cl.iloc[1]["qty"] == 3


def test_book_enforces_the_combined_position_limit():
    tr = pd.DataFrame([_t(1, 0, 30, 40, 100.0, -80.0, 90.0), _t(1, 5, 20, 20, 60.0, -30.0, 30.0), _t(1, 6, 25, 10, 10.0, -5.0, 5.0),
                       _t(1, 31, 40, 50, 20.0, -5.0, 5.0)])
    cl, taken, info = bk.combine(tr, limit=50)
    assert info["cut"] == 1 and info["skipped"] == 1 and len(taken) == 3
    assert taken.iloc[1]["size"] == 10 and taken.iloc[1]["net_pnl"] == 30.0      # 20 contracts cut to the 10 still free
    assert cl.iloc[0]["qty"] == 50 and cl["qty"].max() <= 50
    assert cl.iloc[1]["qty"] == 50 and cl.iloc[1]["n_trades"] == 1               # after the first cluster closed, the full limit is free


def test_book_pick_prefers_uncorrelated_components():
    rng = np.random.default_rng(0)
    a = pd.Series(rng.normal(size=300))
    daily = {"a": a, "b": a * 0.9 + rng.normal(size=300) * 0.1, "c": pd.Series(rng.normal(size=300))}
    picked, left = bk.pick_components(daily, ["a", "b", "c"], 6, 0.7)
    assert picked == ["a", "c"] and "correlation" in left["b"]
    assert bk.pick_components(daily, ["a", "c"], 1, 0.7)[0] == ["a"]
    d = bk.common_days([np.array([1, 2, 3, 5, 6]), np.array([2, 3, 4, 5])])
    assert d.tolist() == [2, 3, 4, 5]
