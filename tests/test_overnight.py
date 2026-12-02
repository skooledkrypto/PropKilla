"""Tests for the overnight-run additions: FastPass payout rules, composed strategies, funnel guards."""
from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd
import pytest

from config.loader import load_costs, load_firm, load_instruments, resolve
from data.synthetic import generate_bars
from research import compose as cp
from research import funnel
from research.backtest.bars import Bars
from research.backtest.engine import EngineConfig, run_backtest
from research.idea_bank import EXITS, FILTERS, SETUPS, build
from research.strategies import build_strategy
from sim import prop_sim as ps

FIRM = load_firm(resolve("config/firms/tradeday_fastpass_50k_eod.yaml"))


def _day(net):
    """One trade with this net result and no excursion beyond it."""
    return np.array([[net, 0.0, min(net, 0.0), max(net, 0.0), max(-net, 0.0), max(net, 0.0), 1.0, 600.0]])


def _funded(days, rules=None, overlay=ps.Overlay()):
    rules = rules or FIRM.reading("strict").funded
    return ps.simulate_account(days, rules, 50000, True, overlay, "funded", len(days))


def test_fastpass_profile_values():
    ev, fu = FIRM.evaluation, FIRM.funded
    assert (ev.profit_target, ev.max_drawdown, ev.consistency_pct, ev.contract_limit(True)) == (3000, 2000, 0.45, 50)
    assert (fu.payout_min_profitable_days, fu.payout_profitable_day_min, fu.payout_max_amount, fu.profit_split) == (5, 150, 1500, 0.80)
    assert fu.contract_limit(True) == 20 and FIRM.fees.eval_cost(200) == 99


def test_payout_needs_five_days_of_150():
    # four $300 days and one $100 day: only 4 qualifying days, so no payout
    att, _, paid = _funded([_day(300)] * 4 + [_day(100)])
    assert att.payout_count == 0 and paid == 0
    # a fifth $300 day makes 5 qualifying days: payout of min(profit, $1,500) at an 80% split
    att, acct, paid = _funded([_day(300)] * 4 + [_day(100), _day(300)])
    assert att.payout_count == 1 and paid == pytest.approx(1500 * 0.80)
    assert acct.balance == pytest.approx(50000 + 1600 - 1500)


def test_payout_cycle_consistency_and_reserve():
    # one $2,000 day out of $2,800 is 71% of the cycle's profit: blocked by the 45% rule
    days = [_day(2000)] + [_day(200)] * 4
    att, _, _ = _funded(days)
    assert att.payout_count == 0
    # the bot's payout reserve leaves profit in the account
    att, acct, paid = _funded([_day(400)] * 5, overlay=ps.Overlay(payout_reserve=1000))
    assert att.payout_count == 1 and paid == pytest.approx(1000 * 0.80) and acct.balance == pytest.approx(51000)


def test_next_payout_needs_a_new_cycle():
    att, _, _ = _funded([_day(400)] * 5 + [_day(400)] * 4)
    assert att.payout_count == 1
    att, _, _ = _funded([_day(400)] * 10)
    assert att.payout_count == 2


def test_daily_profit_cap_usd_skips_later_trades():
    day = np.vstack([_day(700), _day(700)])
    att, acct, _ = _funded([day], overlay=ps.Overlay(daily_profit_cap_usd=600))
    assert att.trades == 1 and att.skipped == 1 and acct.balance == 50700


@pytest.fixture(scope="module")
def mes_bars():
    inst = load_instruments()["MES"]
    return inst, Bars.from_df(generate_bars(inst, date(2024, 1, 2), 60, seed=3), inst)


@pytest.mark.parametrize("setup", sorted(cp.MENU_SETUPS))
def test_composed_setups_are_causal(setup, mes_bars):
    """Trades on the first 40 days must not change when the later days are removed."""
    inst, bars = mes_bars
    costs, eng = load_costs("MES"), EngineConfig(flatten_time=inst.rth_end)
    days = bars.unique_days()
    for variant in cp.MENU_SETUPS[setup][0]:
        p = cp.spec(setup, variant, [("tod", "morning"), ("daily_trend", "with")], {"kind": "trail", "stop": 0.2})
        full = run_backtest(bars, build_strategy("composed", p, inst), costs, eng).trades
        part = run_backtest(bars.slice_days(days[:40]), build_strategy("composed", p, inst), costs, eng).trades
        cut = full[full["trading_day"].isin(days[:40])].reset_index(drop=True)
        pd.testing.assert_frame_equal(cut.drop(columns="trade_id"), part.drop(columns="trade_id"), check_dtype=False)


def test_filters_only_remove_trades_and_exits_are_valid(mes_bars):
    inst, bars = mes_bars
    costs, eng = load_costs("MES"), EngineConfig(flatten_time=inst.rth_end)
    base = run_backtest(bars, build_strategy("composed", cp.spec("orb", {"range_min": 15}), inst), costs, eng).trades
    for f in cp.MENU_FILTERS:
        tr = run_backtest(bars, build_strategy("composed", cp.spec("orb", {"range_min": 15}, [f]), inst), costs, eng).trades
        assert len(tr) <= len(base)
    for ex in cp.MENU_EXITS:
        tr = run_backtest(bars, build_strategy("composed", cp.spec("orb", {"range_min": 15}, (), ex), inst), costs, eng).trades
        assert len(tr) and set(tr["exit_reason"]) <= {"stop", "stop_gap", "target", "max_hold", "flatten_time", "session_end"}
        if ex["kind"] != "bracket":
            assert "target" not in set(tr["exit_reason"])
    with pytest.raises(ValueError):
        cp.spec("orb", {"range_min": 15}, cp.MENU_FILTERS[:3])


def test_delay_moves_entries_one_bar_later(mes_bars):
    inst, bars = mes_bars
    costs, eng = load_costs("MES"), EngineConfig(flatten_time=inst.rth_end)
    a = run_backtest(bars, build_strategy("composed", cp.spec("orb", {"range_min": 15}), inst), costs, eng).trades
    b = run_backtest(bars, build_strategy("composed", cp.spec("orb", {"range_min": 15}, delay_bars=1), inst), costs, eng).trades
    m = a.merge(b, on="trading_day", suffixes=("_a", "_b"))
    assert len(m) > 20 and ((m["entry_time_b"] - m["entry_time_a"]) == pd.Timedelta(minutes=1)).all()


def test_idea_bank_covers_the_whole_menu():
    assert set(SETUPS) == set(cp.MENU_SETUPS) == set(cp.SETUPS)
    assert set(FILTERS) == {f for f, _ in cp.MENU_FILTERS} == set(cp.FILTERS)
    assert set(EXITS) == {e["kind"] for e in cp.MENU_EXITS}
    text = build()
    assert "Total budget for the run: 1,000 trials" in text and all(f"`{s}`" in text for s in cp.MENU_SETUPS)


def test_real_data_run_is_locked():
    # Connor has not set the lock or the split, so the real-data config must refuse to start
    with pytest.raises(funnel.Locked):
        funnel.Run("config/overnight.yaml")


def test_funnel_never_loads_the_holdout_and_enforces_the_budget(tmp_path):
    cfg = tmp_path / "run.yaml"
    text = resolve("config/overnight_synthetic.yaml").read_text(encoding="utf-8")
    text = text.replace("research/runs/synthetic_no_edge", str(tmp_path / "run").replace("\\", "/"))
    text = text.replace("days: 500", "days: 100").replace("trial_budget: 1000", "trial_budget: 40")
    cfg.write_text(text, encoding="utf-8")
    run = funnel.Run(str(cfg), log=lambda *_: None)
    d = run.data("MES")
    assert d["n_holdout"] == 20 and len(d["research"].unique_days()) == 80
    assert len(d["screen_days"]) == 45 and len(d["valid_days"]) == 35
    assert d["research"].unique_days()[-1] == d["valid_days"][-1]
    run.count("A", "MES", [{"k": i} for i in range(40)])
    with pytest.raises(funnel.BudgetExceeded):
        run.count("A", "MYM", [{"k": 99}])
