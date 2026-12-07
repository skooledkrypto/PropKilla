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
    assert fu.contract_limit(True) == 20 and FIRM.fees.eval_cost(200) == 99 and FIRM.fees.eval_fee_regular == 248
    # Connor, 2026-12-06: an intraday dip to the floor is a hard fail in both stages; 3 minimum days, no daily loss limit
    assert ev.eod_breach_check == fu.eod_breach_check == "intraday" and ev.min_trading_days == 3 and ev.daily_loss_limit is None
    assert FIRM.reading("strict").evaluation.drawdown_lock == "none"
    assert FIRM.reading("generous").evaluation.drawdown_lock == "at_start_balance"
    # funded limit: 2 contracts + 1 per $2,000 of end-of-day profit, never above 5
    assert [fu.contract_limit(True, p) for p in (-500, 1999, 2000, 4100, 9000)] == [20, 20, 30, 40, 50]
    assert ev.contract_limit(True, 9000) == 50


def test_intraday_dip_to_the_floor_is_a_hard_fail_in_both_stages():
    ev, fu = FIRM.reading("strict").evaluation, FIRM.reading("strict").funded
    # a trade that dips $2,500 inside the day and closes +$100: the account fails at the floor, in both stages
    dip = np.array([[100.0, 0.0, -2500.0, 100.0, 2500.0, 2600.0, 1.0, 600.0]])
    for rules, stage in ((ev, "evaluation"), (fu, "funded")):
        att, acct, _ = ps.simulate_account([dip, _day(100)], rules, 50000, True, ps.Overlay(), stage, 2)
        assert att.outcome == ps.BLOW and att.dipped and att.days == 1 and acct.failed and acct.balance == 48000
    # a dip that stops $1 above the floor survives
    near = np.array([[100.0, 0.0, -1999.0, 100.0, 1999.0, 2099.0, 1.0, 600.0]])
    att, acct, _ = ps.simulate_account([near], ev, 50000, True, ps.Overlay(), "evaluation", 1)
    assert att.outcome == ps.TIMEOUT and not att.dipped and not acct.failed
    # the floor still trails only at the close: after a +$1,000 day it is 49,000, so a later dip of $2,000 from
    # the new balance of 51,000 fails, and a second trade the same day is checked against the same floor
    att, acct, _ = ps.simulate_account([_day(1000), np.vstack([_day(500), dip[:, :8] * [1, 1, 1, 1, 1, 1, 1, 1]])], ev, 50000, True,
                                       ps.Overlay(stop_when_target_reached=False), "evaluation", 2)
    assert acct.floor == 49000 and att.outcome == ps.BLOW and att.dipped
    # the generous reading no longer relaxes this rule: only the drawdown lock differs
    assert FIRM.reading("generous").evaluation.eod_breach_check == "intraday"
    assert set(FIRM.unknown_rules) == {"drawdown_lock", "payout_consistency_basis"}
    mc = ps.monte_carlo([dip], FIRM.reading("strict"), True, n_sims=20, horizon_days=39, funded_horizon_days=5)
    assert mc.pass_rate == 0 and mc.blow_rate == 1 and mc.eval_dip_rate == 1 and mc.funded_dip_rate == 1
    # closing at or below the floor fails at the close
    att, acct, _ = ps.simulate_account([_day(-2000)], ev, 50000, True, ps.Overlay(), "evaluation", 1)
    assert att.outcome == ps.BLOW
    # strict reading: the floor keeps trailing above the starting balance
    ov = ps.Overlay(stop_when_target_reached=False)
    att, acct, _ = ps.simulate_account([_day(1300), _day(1300)], ev, 50000, True, ov, "evaluation", 2)
    assert acct.floor == 50600


def _risk_day(net, risk, qty=1.0):
    return np.array([[net, 0.0, min(net, 0.0), max(net, 0.0), max(-net, 0.0), max(net, 0.0), qty, 600.0, risk]])


def test_risk_sizing_and_funded_limit():
    ev, fu = FIRM.reading("strict").evaluation, FIRM.reading("strict").funded
    # $35 stop-out per contract, $300 cap -> 8 contracts; a +$10 trade becomes +$80
    att, acct, _ = ps.simulate_account([_risk_day(10, 35)], ev, 50000, True, ps.Overlay(risk_per_trade_usd=300), "evaluation", 1)
    assert att.qty_sum == 8 and acct.balance == pytest.approx(50080)
    # one contract already costs more than the cap: skipped
    att, acct, _ = ps.simulate_account([_risk_day(10, 450)], ev, 50000, True, ps.Overlay(risk_per_trade_usd=400), "evaluation", 1)
    assert att.trades == 0 and att.risk_skipped == 1 and acct.balance == 50000
    # $4 stop-out, $400 cap -> 100 wanted; evaluation limit 50 micros
    att, _, _ = ps.simulate_account([_risk_day(1, 4)], ev, 50000, True, ps.Overlay(risk_per_trade_usd=400), "evaluation", 1)
    assert att.qty_sum == 50 and att.clipped == 1
    # funded: 20 micros, growing with profit at the previous close (+$2,000 a day at 20 micros)
    att, acct, _ = ps.simulate_account([_risk_day(100, 4)] * 3, fu, 50000, True, ps.Overlay(risk_per_trade_usd=400), "funded", 3)
    assert att.qty_sum == 20 + 30 + 40          # profit 2,000 then 5,000 at the previous close


def test_speed_gate_counts_a_late_pass_as_a_fail():
    strict = FIRM.reading("strict")
    pool = [_day(120)]                                   # $120 a day: $3,000 needs 25 days
    fast = ps.monte_carlo(pool, strict, True, n_sims=20, horizon_days=21, funded_horizon_days=5)
    # Connor, 2026-12-06: 39 trading days. $80 a day needs 38 days (passes on the last allowed days); $75 needs 40 (fails)
    assert ps.monte_carlo([_day(80)], strict, True, n_sims=5, horizon_days=39, funded_horizon_days=5).pass_rate == 1
    late = ps.monte_carlo([_day(75)], strict, True, n_sims=5, horizon_days=39, funded_horizon_days=5)
    assert late.pass_rate == 0 and late.timeout_rate == 1
    slow = ps.monte_carlo(pool, strict, True, n_sims=20, horizon_days=120, funded_horizon_days=5)
    assert fast.pass_rate == 0 and fast.timeout_rate == 1 and slow.pass_rate == 1 and slow.median_days_to_pass == 25
    quick = ps.monte_carlo([_day(400)], strict, True, n_sims=20, horizon_days=21, funded_horizon_days=5)
    assert quick.pass_rate == 1 and quick.pass_within == {10: 1.0, 15: 1.0, 21: 1.0} and quick.median_days_to_pass == 8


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


def test_real_data_run_needs_the_split(tmp_path):
    # the lock is open (Connor, 2026-12-02), but a real-data run without a split must still refuse to start
    cfg = tmp_path / "run.yaml"
    text = resolve("config/overnight.yaml").read_text(encoding="utf-8").replace("screen: 0.40", "screen: null")
    cfg.write_text(text.replace("research/runs/2026-12-05", str(tmp_path / "r").replace("\\", "/")), encoding="utf-8")
    with pytest.raises(funnel.Locked):
        funnel.Run(str(cfg))


def test_gate_file_has_connors_gates():
    from config.loader import load_yaml
    th, cfg = load_yaml("config/thresholds.yaml"), load_yaml("config/overnight.yaml")
    assert (th["max_eval_days"], th["min_trades_per_day"], th["require_recent_12m_profit"]) == (39, 1.0, True)
    assert "min_active_day_frac" not in th
    assert (th["min_oos_trades"], th["min_mc_pass_rate"], th["min_deflated_sharpe_prob"], th["max_pbo"]) == (200, 0.60, 0.95, 0.50)
    assert cfg["prop_sim"]["funded_horizon_days"] == 60          # overnight.yaml is the Round 1 record (21-day horizon)
    assert cfg["instruments"] == ["MES", "M2K", "MYM", "MCL", "MNQ"] and cfg["trial_budget"] == 1000
    assert cfg["split"] == {"screen": 0.40, "validate": 0.40, "holdout": 0.20}
    assert cfg["risk_grid"]["risk_per_trade_usd"] == [200, 300, 400]


def test_breadth_filter_uses_no_later_data(mes_bars):
    inst, bars = mes_bars
    costs, eng = load_costs("MES"), EngineConfig(flatten_time=inst.rth_end)
    days = bars.unique_days()
    move = cp.session_move(bars)
    p = cp.spec("ts_mom", {"look_min": 30, "k": 0.3}, [("index_agree", "with")])
    try:
        cp.CROSS.update({"A": move, "B": move, "C": move})
        full = run_backtest(bars, build_strategy("composed", p, inst), costs, eng).trades
        assert len(full) > 10
        cut_bars = bars.slice_days(days[:40])
        for k in "ABC":
            cp.CROSS[k] = move[move.index <= cut_bars.index[-1]]
        part = run_backtest(cut_bars, build_strategy("composed", p, inst), costs, eng).trades
    finally:
        cp.CROSS.clear()
    cut = full[full["trading_day"].isin(days[:40])].reset_index(drop=True)
    pd.testing.assert_frame_equal(cut.drop(columns="trade_id"), part.drop(columns="trade_id"), check_dtype=False)


def test_funnel_never_loads_the_holdout_and_enforces_the_budget(tmp_path):
    cfg = tmp_path / "run.yaml"
    text = resolve("config/overnight_synthetic.yaml").read_text(encoding="utf-8")
    text = text.replace("research/runs/synthetic_no_edge", str(tmp_path / "run").replace("\\", "/"))
    text = text.replace("days: 500", "days: 100").replace("trial_budget: 1000", "trial_budget: 40")
    cfg.write_text(text, encoding="utf-8")
    run = funnel.Run(str(cfg), log=lambda *_: None)
    d = run.data("MES")
    assert d["n_holdout"] == 20 and len(d["research"].unique_days()) == 80
    assert len(d["screen_days"]) == 40 and len(d["valid_days"]) == 40
    assert d["research"].unique_days()[-1] == d["valid_days"][-1]
    run.count("A", "MES", [{"k": i} for i in range(40)])
    with pytest.raises(funnel.BudgetExceeded):
        run.count("A", "MYM", [{"k": 99}])
