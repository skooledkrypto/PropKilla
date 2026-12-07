"""Tests for the Round 2 menu: every setup and filter is causal (own bars and cross-market data), caps, calendars."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from config.loader import load_costs, load_instruments, load_yaml
from data.synthetic import generate_bars
from research import compose as cp
from research import round2 as r2
from research.backtest.bars import Bars
from research.backtest.engine import EngineConfig, run_backtest
from research.strategies import build_strategy

N_DAYS, CUT = 90, 60


@pytest.fixture(scope="module")
def world():
    insts = load_instruments()
    bars = {s: Bars.from_df(generate_bars(insts[s], date(2024, 1, 2), N_DAYS, seed=3 + i), insts[s]) for i, s in enumerate(r2.ALL5)}
    keep = (dict(r2.XD), r2.ML_FIRST_TRAIN_DAYS, r2.ML_STEP_DAYS)
    r2.set_cross({s: r2.cross_frame(b) for s, b in bars.items()})
    r2.ML_FIRST_TRAIN_DAYS, r2.ML_STEP_DAYS = 30, 15        # so the short synthetic sample produces predictions
    r2.KRONOS.update({s: pd.DataFrame({"h3": np.sin(np.arange(len(b)) / 7.0) * 0.2, "h6": np.cos(np.arange(len(b)) / 9.0) * 0.2},
                                      index=b.index) for s, b in bars.items()})
    yield insts, bars
    r2.set_cross(keep[0])
    r2.ML_FIRST_TRAIN_DAYS, r2.ML_STEP_DAYS = keep[1], keep[2]
    r2.KRONOS.clear()


def _run(bars, inst, p):
    return run_backtest(bars, build_strategy("composed2", p, inst), load_costs(inst.symbol), EngineConfig(flatten_time=inst.rth_end)).trades


@pytest.mark.parametrize("setup", sorted(r2.SETUPS2))
def test_round2_setups_are_causal_including_cross_market_data(setup, world):
    """Trades on the first 60 days must not change when the later days are removed from this instrument's bars
    AND from every other instrument's series."""
    insts, bars = world
    sym = "MES"
    b, days = bars[sym], bars[sym].unique_days()
    n_total = 0
    for variant in r2.SETUPS2[setup][1]:
        if not r2.offered(setup, variant, sym):
            continue
        p = r2.MENU.spec(setup, variant, [("persist", "trend")] if setup == "x_catchup" else [], {"kind": "trail", "stop": 0.2})
        full = _run(b, insts[sym], p)
        cut_bars = b.slice_days(days[:CUT])
        with r2.cross_cut(cut_bars.index[-1]):
            part = _run(cut_bars, insts[sym], p)
        cut = full[full["trading_day"].isin(days[:CUT])].reset_index(drop=True)
        pd.testing.assert_frame_equal(cut.drop(columns="trade_id"), part.drop(columns="trade_id"), check_dtype=False)
        n_total += len(full)
    assert n_total > 0, "the setup never traded on the synthetic sample, so the test proved nothing"


def test_session_setups_trade_outside_regular_hours_and_others_do_not(world):
    insts, bars = world
    inst = insts["MES"]
    r0 = cp.session_minute(inst.rth_start)
    for setup in ("asia_break", "handoff_mom"):
        tr = _run(bars["MES"], inst, r2.MENU.spec(setup, r2.SETUPS2[setup][1][0]))
        smin = (tr["signal_time"].dt.tz_convert("America/Chicago").dt.hour * 60 + tr["signal_time"].dt.tz_convert("America/Chicago").dt.minute - 1020) % 1440
        assert len(tr) and (smin < r0).any()
    tr = _run(bars["MES"], inst, r2.MENU.spec("noise_break", {"mult": 1.0}))
    smin = (tr["signal_time"].dt.tz_convert("America/Chicago").dt.hour * 60 + tr["signal_time"].dt.tz_convert("America/Chicago").dt.minute - 1020) % 1440
    assert len(tr) and (smin >= r0).all()


def test_filters_only_remove_trades(world):
    insts, bars = world
    base = _run(bars["MES"], insts["MES"], r2.MENU.spec("xs_mom", {"look": 30}))
    for f in r2.MENU_FILTERS2:
        if f[0] == "index_agree":
            continue
        tr = _run(bars["MES"], insts["MES"], r2.MENU.spec("xs_mom", {"look": 30}, [f]))
        assert len(tr) <= len(base)
    with pytest.raises(ValueError):
        r2.MENU.spec("xs_mom", {"look": 30}, r2.MENU_FILTERS2[:3])


def test_event_calendars_and_filter(world):
    macro, eia = r2.event_days("macro"), r2.event_days("eia")
    assert date(2022, 6, 15).toordinal() in macro and date(2024, 9, 18).toordinal() in macro      # FOMC
    assert date(2025, 10, 24).toordinal() in macro and date(2025, 11, 13).toordinal() not in macro   # shutdown: CPI moved / cancelled
    assert date(2025, 11, 20).toordinal() in macro                                                # delayed jobs report
    assert date(2022, 6, 22).toordinal() not in eia and date(2022, 6, 29).toordinal() in eia      # no release that week
    assert date(2024, 12, 27).toordinal() in eia and date(2024, 12, 25).toordinal() not in eia    # holiday week moved to Friday
    insts, bars = world
    ctx = cp.get_ctx(bars["MES"])
    allow, _ = r2.f_event(ctx, {"state": "avoid"})
    assert not allow[bars["MES"].day == date(2024, 1, 31).toordinal()].any() and allow[bars["MES"].day == date(2024, 1, 30).toordinal()].all()


def test_round2_registration_matches_the_idea_bank_and_the_caps():
    cfg, th = load_yaml("config/round2.yaml"), load_yaml("config/thresholds.yaml")
    assert cfg["trial_budget"] == 677 and sum(cfg["family_budget"].values()) == 652 <= 677
    assert cfg["family_budget"]["ml"] <= 150 and cfg["family_budget"]["kronos"] <= 30
    # every family can pay for Stage A plus at least one full run of its survivor
    path, short = cfg["rules"]["path_trials"], cfg["rules"]["short_path"]
    assert path == 8 + 3 + len(r2.MENU_EXITS2) + 12 + 6 and len(r2.MENU_FILTERS2) == 8
    assert cfg["prop_sim"]["horizon_days"] == th["max_eval_days"] == 39 and cfg["prop_sim"]["funded_horizon_days"] == 60
    assert cfg["split"] == {"screen": 0.40, "validate": 0.40, "holdout": 0.20}
    assert cfg["risk_grid"]["risk_per_trade_usd"] == [200, 300, 400]
    assert set(cfg["family_budget"]) == set(r2.FAMILIES)
    # Stage A cost per family is inside its cap, and no Round 2 setup reuses a Round 1 setup name
    cost = {}
    for sym in cfg["instruments"]:
        for fam, _ in r2.MENU.stage_a(sym):
            cost[fam] = cost.get(fam, 0) + 1
    assert cost == {"xmkt": 52, "xsec": 45, "sess": 40, "imom": 10, "regime": 20, "other": 10, "ml": 40, "kronos": 8}
    assert all(cost[f] + short.get(f, path) <= cfg["family_budget"][f] for f in cost)
    assert not set(r2.SETUPS2) & set(cp.MENU_SETUPS)
    text = open("research/IDEA_BANK_ROUND2.md", encoding="utf-8").read()
    assert all(f"`{s}`" in text for s in r2.SETUPS2) and "677" in text
    assert len(r2.MENU_EXITS2) == 16 and all(r2.MENU.exit_neighbours(k) for k in range(16))
