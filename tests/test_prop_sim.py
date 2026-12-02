import numpy as np
import pandas as pd
import pytest

from config.loader import AccountRules, Fees, FirmProfile, load_firms
from risk.rules import BREACH_DAILY_LOSS, BREACH_DRAWDOWN, OK, PAUSED, AccountTracker
from sim import prop_sim as ps
from sim.zero_edge import analytic_static_pass_rate


def rules(**kw):
    base = dict(max_drawdown=1000, drawdown_type="intraday_trailing", profit_target=1500)
    return AccountRules(**{**base, **kw})


def t(net, mae=None, mfe=None, dd=None, qty=1, comm=0.0, ru=None):
    """One trade row: gross, comm, mae, mfe, dd, ru, qty, hold."""
    mae = min(net, 0.0) if mae is None else mae
    mfe = max(net, 0.0) if mfe is None else mfe
    dd = max(-mae, mfe - net) if dd is None else dd
    ru = max(mfe, net - mae) if ru is None else ru
    return [net + comm, comm, mae, mfe, dd, ru, qty, 60.0]


def day(*rows):
    return np.array(rows, dtype=float).reshape(-1, 8)


# -------------------------------------------------------------- AccountTracker
def test_intraday_trailing_follows_unrealized_peak():
    a = AccountTracker(rules(), 25000)
    assert a.floor == 24000
    # trade ran +600 unrealized, closed +100: the floor trails the +600 peak, not the close
    assert a.on_trade(100, mae=-50, mfe=600, dd=500) == OK
    assert a.peak == 25600 and a.floor == 24600 and a.balance == 25100
    # only 500 of room is left although the account is up
    assert a.on_trade(-499, mae=-499, mfe=0, dd=499) == OK
    assert a.on_trade(-10, mae=-10, mfe=0, dd=10) == BREACH_DRAWDOWN
    assert a.failed and a.balance == a.floor


def test_mae_breach_even_if_trade_closes_green():
    a = AccountTracker(rules(), 25000)
    assert a.on_trade(+300, mae=-1000, mfe=300, dd=1000) == BREACH_DRAWDOWN
    b = AccountTracker(rules(), 25000)
    assert b.on_trade(+300, mae=-999, mfe=300, dd=999) == OK


def test_intra_trade_runup_then_pullback_breaches_intraday_only():
    # up 800 then back 1000 inside one trade: floor trails to -200, equity touches -200 -> breach
    a = AccountTracker(rules(), 25000)
    assert a.on_trade(-150, mae=-200, mfe=800, dd=1000) == BREACH_DRAWDOWN
    e = AccountTracker(rules(drawdown_type="eod_trailing"), 25000)
    assert e.on_trade(-150, mae=-200, mfe=800, dd=1000) == OK


def test_lock_at_start_balance():
    a = AccountTracker(rules(drawdown_lock="at_start_balance"), 25000)
    a.on_trade(1500, mfe=1500)
    assert a.floor == 25000           # locked, not 25500
    a.on_trade(900, mfe=900)
    assert a.floor == 25000 and a.balance == 27400
    # with the lock, a 1000 pullback inside a trade is survivable far above the floor
    assert a.on_trade(-900, mae=-1000, mfe=100, dd=1100) == OK
    no_lock = AccountTracker(rules(), 25000)
    no_lock.on_trade(2400, mfe=2400)
    assert no_lock.floor == 26400
    assert no_lock.on_trade(-900, mae=-1000, mfe=100, dd=1100) == BREACH_DRAWDOWN


def test_eod_trailing_moves_only_at_day_end():
    a = AccountTracker(rules(drawdown_type="eod_trailing"), 25000)
    a.on_trade(800, mfe=900)
    assert a.floor == 24000           # unchanged intraday
    a.on_trade(-600)
    a.end_day()
    assert a.balance == 25200 and a.floor == 24200 and a.days_traded == 1
    a.on_trade(-1000, mae=-1000)
    assert a.failed


def test_eod_breach_check_modes():
    intraday = AccountTracker(rules(drawdown_type="eod_trailing", eod_breach_check="intraday"), 25000)
    assert intraday.on_trade(-200, mae=-1000) == BREACH_DRAWDOWN
    eod = AccountTracker(rules(drawdown_type="eod_trailing", eod_breach_check="eod"), 25000)
    assert eod.on_trade(-200, mae=-1000) == OK and eod.end_day() == OK
    eod.on_trade(-800)
    assert eod.end_day() == BREACH_DRAWDOWN


def test_static_drawdown_never_moves():
    a = AccountTracker(rules(drawdown_type="static"), 25000)
    a.on_trade(2000, mfe=2500)
    a.end_day()
    assert a.floor == 24000


def test_daily_loss_fail_and_pause():
    a = AccountTracker(rules(daily_loss_limit=400), 25000)
    a.on_trade(-250)
    assert a.on_trade(+50, mae=-150) == BREACH_DAILY_LOSS and a.balance == 24600
    p = AccountTracker(rules(daily_loss_limit=400, daily_loss_action="pause"), 25000)
    p.on_trade(-250)
    assert p.on_trade(-300) == PAUSED and p.balance == 24600 and not p.can_trade()
    p.end_day()
    assert p.can_trade() and not p.failed


def test_max_trades_per_day():
    a = AccountTracker(rules(max_trades_per_day=2), 25000)
    a.on_trade(1)
    a.on_trade(1)
    assert not a.can_trade()
    a.end_day()
    assert a.can_trade()


def test_pass_needs_target_min_days_and_consistency():
    r = rules(consistency_pct=0.30, min_trading_days=5, drawdown_type="static")
    a = AccountTracker(r, 25000)
    a.on_trade(1500)
    a.end_day()
    assert not a.passed()                       # one day, 100% of profit in one day
    assert a.required_profit() == pytest.approx(5000)   # consistency: 1500 best day needs 5000 total
    for _ in range(4):
        a.on_trade(300)
        a.end_day()
    assert a.days_traded == 5 and a.profit == 2700 and not a.passed()   # 1500/2700 = 56% > 30%
    b = AccountTracker(r, 25000)
    for _ in range(4):
        b.on_trade(400)
        b.end_day()
    assert not b.passed()                       # target hit (1600) but only 4 days
    b.on_trade(100)
    b.end_day()
    assert b.passed()                           # 5 days, best day 400 <= 30% of 1700


# ------------------------------------------------------------------ simulator
def firm(**ev):
    return FirmProfile(id="t", firm="T", plan="t", verified=False, account_size=25000,
                       evaluation=rules(**ev), fees=Fees(eval_fee=100, eval_fee_period="monthly", activation_fee=50),
                       funded=AccountRules(max_drawdown=1000, drawdown_type="eod_trailing", profit_split=0.9,
                                           payout_min_balance_buffer=500, payout_min_amount=100,
                                           payout_min_trading_days=2, payout_every_n_days=2))


def test_simulate_pass_blow_timeout():
    f = firm(min_trading_days=2, drawdown_type="static")
    win, lose, none = day(t(800)), day(t(-600)), day()
    att, acct, _ = ps.simulate_account([win, win, win], f.evaluation, 25000, True)
    assert att.outcome == ps.PASS and att.days == 2 and att.profit == 1600
    att, _, _ = ps.simulate_account([lose, lose, win], f.evaluation, 25000, True)
    assert att.outcome == ps.BLOW and att.days == 2 and att.fail_reason == BREACH_DRAWDOWN
    att, _, _ = ps.simulate_account([none, win, none], f.evaluation, 25000, True)
    assert att.outcome == ps.TIMEOUT and att.days == 3


def test_target_reached_before_min_days_still_trades_the_required_days():
    # Regression: the account used to stop one trading day short of the minimum and time out.
    for min_days, want_days in ((4, 4), (5, 5), (8, 8)):
        f = firm(min_trading_days=min_days, drawdown_type="static")
        att, acct, _ = ps.simulate_account([day(t(400))] * 30, f.evaluation, 25000, True)
        assert att.outcome == ps.PASS and att.days == want_days and acct.days_traded == want_days
    # once today is a counted trading day and the target is met, later trades that day are skipped
    f = firm(min_trading_days=2, drawdown_type="static")
    att, _, _ = ps.simulate_account([day(t(800), t(800)), day(t(100), t(-900))], f.evaluation, 25000, True)
    assert att.outcome == ps.PASS and att.trades == 3 and att.skipped == 1


def test_unknown_rule_readings_change_the_result():
    # A trade that dips 1,100 intraday and closes +400: fails an EOD account only if intraday dips count.
    f = FirmProfile(id="t", firm="T", plan="t", verified=False, account_size=25000,
                    evaluation=rules(drawdown_type="eod_trailing", min_trading_days=1),
                    fees=Fees(eval_fee=100), funded=None,
                    unknown_rules={"eod_breach_check": {"strict": "intraday", "generous": "eod"}})
    pool = [day(t(400, mae=-1100, mfe=400))]
    strict = ps.monte_carlo(pool, f.reading("strict"), True, n_sims=50, horizon_days=20, seed=1)
    generous = ps.monte_carlo(pool, f.reading("generous"), True, n_sims=50, horizon_days=20, seed=1)
    assert strict.pass_rate == 0.0 and strict.blow_rate == 1.0
    assert generous.pass_rate == 1.0
    # no lock (strict): the floor keeps trailing above the start balance; lock (generous): it stops there
    f2 = FirmProfile(id="t", firm="T", plan="t", verified=False, account_size=25000,
                     evaluation=rules(drawdown_type="eod_trailing", profit_target=5000), fees=Fees(), funded=None,
                     unknown_rules={"drawdown_lock": {"strict": "none", "generous": "at_start_balance"}})
    seq = [day(t(1000)), day(t(1000)), day(t(-900))]         # peak 27,000, then a 900 loss
    a = AccountTracker(f2.reading("strict").evaluation, 25000)
    b = AccountTracker(f2.reading("generous").evaluation, 25000)
    for acct in (a, b):
        for d in seq[:2]:
            acct.on_trade(d[0][0]); acct.end_day()
    assert a.floor == 26000 and b.floor == 25000


def test_contract_limit_scales_trades():
    f = firm(max_contracts=2, max_contracts_unit="micros", drawdown_type="static", min_trading_days=1)
    big = day(t(-4000, qty=10))             # 10 lots losing 4000; clipped to 2 lots = -800
    att, acct, _ = ps.simulate_account([big], f.evaluation, 25000, True)
    assert att.clipped == 1 and acct.balance == pytest.approx(24200) and att.outcome == ps.TIMEOUT
    minis = firm(max_contracts=2, max_contracts_unit="minis", drawdown_type="static")
    att, acct, _ = ps.simulate_account([big], minis.evaluation, 25000, True)
    assert att.clipped == 0 and att.outcome == ps.BLOW      # 2 minis = 20 micros allowed


def test_overlay_stops():
    f = firm(drawdown_type="static", min_trading_days=1, consistency_pct=None)
    d = day(t(400), t(400), t(-300))
    capped = ps.Overlay(daily_profit_cap_pct_of_target=0.25)      # cap = 375
    att, acct, _ = ps.simulate_account([d], f.evaluation, 25000, True, capped)
    assert att.skipped == 2 and acct.day_profits == [400]
    stop = ps.Overlay(daily_loss_stop=250)
    att, acct, _ = ps.simulate_account([day(t(-300), t(-300), t(900))], f.evaluation, 25000, True, stop)
    assert att.skipped == 2 and acct.balance == 24700
    # once the target is reached the bot stops, so it cannot give the pass back the same day
    att, acct, _ = ps.simulate_account([day(t(1500), t(-900))], f.evaluation, 25000, True, ps.Overlay())
    assert att.outcome == ps.PASS
    att, _, _ = ps.simulate_account([day(t(1500), t(-900))], f.evaluation, 25000, True,
                                    ps.Overlay(stop_when_target_reached=False))
    assert att.outcome == ps.TIMEOUT


def test_funded_payouts():
    f = firm()
    days = [day(t(400))] * 6
    att, acct, payouts = ps.simulate_account(days, f.funded, 25000, True, stage="funded", max_days=6)
    # day 2: balance 25800, buffer 500 -> withdraw 300; day 4: 25500+800=26300 -> 800; day 6: 800
    assert payouts == pytest.approx((300 + 800 + 800) * 0.9)
    assert acct.balance == pytest.approx(25500) and att.outcome == ps.TIMEOUT


def test_flip_pool_is_zero_mean_gross_and_keeps_costs():
    d = day(t(500, mae=-100, mfe=700, dd=300, ru=650, comm=3.0), t(-200, mae=-250, mfe=40, comm=3.0))
    f = ps.flip_day(d)
    assert f[0, ps.GROSS] == -503 and f[0, ps.COMM] == 3 and f[0, ps.MAE] == -700 and f[0, ps.MFE] == 100
    assert f[0, ps.DD] == 650 and f[0, ps.RU] == 300
    pool = ps.flip_pool([d])
    assert sum(x[:, ps.GROSS].sum() for x in pool) == pytest.approx(0)


def test_build_day_pool_keeps_empty_days_and_order():
    trades = pd.DataFrame({
        "entry_time": pd.to_datetime(["2025-01-07 10:00", "2025-01-07 09:00", "2025-01-09 09:00"], utc=True),
        "trading_day": [10, 10, 12], "gross_pnl": [1.0, 2.0, 3.0], "commission": 0.5, "mae_usd": -1.0,
        "mfe_usd": 1.0, "intra_dd_usd": 1.0, "intra_ru_usd": 1.0, "qty": 1, "hold_seconds": 30.0})
    pool = ps.build_day_pool(trades, [10, 11, 12])
    assert [len(d) for d in pool] == [2, 0, 1] and pool[0][0, ps.GROSS] == 2.0
    with pytest.raises(ValueError):
        ps.build_day_pool(trades, [10, 11])


def test_monte_carlo_coin_flip_matches_gamblers_ruin():
    """Fair +-100 bets vs a STATIC 1000 drawdown and 1500 target: P(pass) = D/(D+T) = 40%."""
    f = firm(drawdown_type="static", min_trading_days=0)
    pool = [day(t(100)), day(t(-100))]
    r = ps.monte_carlo(pool, f, True, n_sims=3000, horizon_days=2000, seed=1)
    assert r.pass_rate == pytest.approx(analytic_static_pass_rate(1000, 1500), abs=0.03)
    assert r.pass_rate + r.blow_rate + r.timeout_rate == pytest.approx(1.0)
    assert r.pass_rate_ci95[0] < r.pass_rate < r.pass_rate_ci95[1]
    # an intraday trailing drawdown is strictly harsher than a static one for the same coin flip
    trailing = ps.monte_carlo(pool, firm(min_trading_days=0), True, n_sims=3000, horizon_days=2000, seed=1)
    assert trailing.pass_rate < r.pass_rate - 0.05


def test_monte_carlo_ev_and_costs():
    f = firm(drawdown_type="static", min_trading_days=1)
    sure = ps.monte_carlo([day(t(800))], f, True, n_sims=50, horizon_days=30, funded_horizon_days=6, seed=0)
    assert sure.pass_rate == 1.0 and sure.avg_days_to_pass == 2 and sure.exp_eval_cost == 100
    assert sure.cost_per_pass == 150                       # 100 eval + 50 activation
    assert sure.funded_payout_mean > 0 and sure.ev_per_attempt == pytest.approx(sure.funded_payout_mean - 150)
    never = ps.monte_carlo([day(t(-600))], f, True, n_sims=50, horizon_days=30, seed=0)
    assert never.pass_rate == 0 and never.blow_rate == 1 and never.cost_per_pass == float("inf")
    assert never.ev_per_attempt == pytest.approx(-100) and never.blow_reasons == {BREACH_DRAWDOWN: 50}
    slow = ps.monte_carlo([day()], f, True, n_sims=10, horizon_days=45, seed=0)
    assert slow.timeout_rate == 1 and slow.exp_eval_cost == 300    # 45 trading days = 3 monthly fees


def test_replay_history_and_hold_rule():
    f = firm(drawdown_type="static", min_trading_days=1)
    pool = [day(t(800)), day(t(800)), day(t(-600)), day(t(-600)), day(t(100))]
    atts = ps.replay_history(pool, f, True)
    assert [a.outcome for a in atts] == [ps.PASS, ps.BLOW, ps.TIMEOUT]
    trades = pd.DataFrame({"hold_seconds": [5, 20, 30, 4], "net_pnl": [100.0, 50.0, -20.0, 10.0]})
    rule = {"min_hold_seconds": 10, "min_fraction_of_trades": 0.5, "min_fraction_of_profit": 0.5}
    out = ps.hold_rule_check(trades, rule)
    assert out["frac_trades"] == 0.5 and out["ok"] is False


def test_real_profiles_run(mnq):
    firms = load_firms()
    pool = [day(t(150, mae=-80, mfe=200)), day(t(-120, mae=-120, mfe=30)), day()]
    for f in firms.values():
        r = ps.monte_carlo(pool, f, True, n_sims=100, horizon_days=40, seed=3)
        assert 0 <= r.pass_rate <= 1 and np.isfinite(r.ev_per_attempt)
