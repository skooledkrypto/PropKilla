import pytest

from config.loader import AccountRules, ConfigError, Fees, load_costs, load_firm, load_firms, load_instruments


def test_instruments_specs():
    inst = load_instruments()
    assert {"MNQ", "MES", "MYM", "M2K", "MGC", "MCL"} <= set(inst)
    assert inst["MNQ"].point_value == pytest.approx(2.0)
    assert inst["MES"].point_value == pytest.approx(5.0)
    assert inst["MYM"].point_value == pytest.approx(0.5)
    assert inst["M2K"].point_value == pytest.approx(5.0)
    assert inst["MGC"].point_value == pytest.approx(10.0)
    assert inst["MCL"].point_value == pytest.approx(100.0)
    assert inst["MNQ"].round_to_tick(20000.13) == 20000.25


def test_firm_profiles_load():
    firms = load_firms()
    assert "tradeday_25k_intraday" not in firms          # intraday plans are disabled (Connor, 2026-12-05)
    td = load_firm("config/firms/disabled/tradeday_25k_intraday.yaml")
    assert td.evaluation.profit_target == 1500 and td.evaluation.max_drawdown == 1000
    assert td.evaluation.drawdown_type == "intraday_trailing"
    assert td.evaluation.consistency_pct == 0.30 and td.evaluation.min_trading_days == 5
    assert firms["tradeday_25k_eod"].evaluation.drawdown_type == "eod_trailing"
    assert firms["tradeday_25k_eod"].funded.drawdown_type == "eod_trailing"
    for fid in ("mffu_50k_template", "fundednext_50k_template", "tradeify_50k_template"):
        assert firms[fid].verified is False and not firms[fid].is_verified
    assert not td.is_verified  # "partial" is not verified


def test_unknown_rule_readings():
    firms = load_firms()
    eod = firms["tradeday_25k_eod"]
    assert set(eod.unknown_rules) == {"max_contracts_unit", "drawdown_lock", "eod_breach_check", "flatten_by"}
    s, g = eod.reading("strict"), eod.reading("generous")
    assert s.evaluation.contract_limit(True) == 2 and g.evaluation.contract_limit(True) == 20
    assert s.evaluation.drawdown_lock == "none" and g.evaluation.drawdown_lock == "at_start_balance"
    assert s.evaluation.eod_breach_check == "intraday" and g.evaluation.eod_breach_check == "eod"
    assert s.funded.drawdown_lock == "none" and g.funded.drawdown_lock == "at_start_balance"
    assert s.evaluation.flatten_by < g.evaluation.flatten_by
    one = eod.reading(("drawdown_lock",))
    assert one.evaluation.drawdown_lock == "at_start_balance" and one.evaluation.eod_breach_check == "intraday"
    assert "eod_breach_check" not in load_firm("config/firms/disabled/tradeday_25k_intraday.yaml").unknown_rules
    plain = firms["mffu_50k_template"]
    assert plain.reading("generous") is plain            # nothing unconfirmed is modelled for templates
    with pytest.raises(ConfigError):
        eod.reading(("nope",))


def test_unknown_rules_are_validated(tmp_path):
    base = ("id: x\nfirm: X\nplan: p\nverified: false\naccount_size: 25000\n"
            "evaluation: {profit_target: 1500, max_drawdown: 1000, drawdown_type: static}\n")
    for bad in ("unknown_rules: {not_a_rule: {strict: 1, generous: 2}}\n",
                "unknown_rules: {drawdown_lock: {strict: none}}\n",
                "unknown_rules: {drawdown_lock: {strict: none, generous: sometimes}}\n"):
        p = tmp_path / "x.yaml"
        p.write_text(base + bad, encoding="utf-8")
        with pytest.raises(ConfigError):
            load_firm(p)


def test_contract_limit_units():
    r = AccountRules(max_drawdown=1000, drawdown_type="static", max_contracts=2, max_contracts_unit="minis")
    assert r.contract_limit(is_micro=True) == 20 and r.contract_limit(is_micro=False) == 2
    r2 = AccountRules(max_drawdown=1000, drawdown_type="static", max_contracts=2, max_contracts_unit="unconfirmed")
    assert r2.contract_limit(is_micro=True) == 2  # strict reading


def test_bad_values_rejected():
    with pytest.raises(ConfigError):
        AccountRules(max_drawdown=1000, drawdown_type="weird")
    with pytest.raises(ConfigError):
        AccountRules(max_drawdown=-1, drawdown_type="static")
    with pytest.raises(ConfigError):
        load_firms(ids=["nope"])


def test_fees_and_costs():
    assert Fees(eval_fee=100, eval_fee_period="monthly").eval_cost(22) == 200
    assert Fees(eval_fee=100, eval_fee_period="monthly").eval_cost(3) == 100
    assert Fees(eval_fee=100, eval_fee_period="one_time").eval_cost(80) == 100
    c = load_costs("MNQ")
    assert c.commission_per_contract_round_turn >= 0 and c.slippage_ticks_per_side >= 0
