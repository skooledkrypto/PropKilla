"""The pipeline must see an edge when one really exists, and must not see one in noise.

`open_drive` is an artificial edge injected into synthetic data for this test only.
"""
from datetime import date

import pytest

from config.loader import Costs, load_firms, load_yaml
from data.synthetic import SyntheticSpec, generate_bars
from research.backtest.bars import Bars
from research.backtest.engine import EngineConfig, run_backtest
from research.strategies import build_strategy
from sim import prop_sim as ps
from validation import stats as st

COSTS = Costs(1.5, 1, 0, 1)


def _run(mnq, open_drive):
    spec = SyntheticSpec(start_price=20000.0, open_drive=open_drive)
    bars = Bars.from_df(generate_bars(mnq, date(2024, 1, 2), 150, seed=21, spec=spec), mnq)
    params = load_yaml("config/strategies.yaml")["strategies"]["orb"]["params"]
    trades = run_backtest(bars, build_strategy("orb", params, mnq), COSTS, EngineConfig(flatten_time="15:00")).trades
    days = bars.unique_days()
    firm = load_firms()["tradeday_25k_eod"]
    pool = ps.build_day_pool(trades, days)
    real = ps.monte_carlo(pool, firm, True, n_sims=400, horizon_days=60, seed=1)
    matched = ps.monte_carlo(ps.flip_pool(pool), firm, True, n_sims=400, horizon_days=60, seed=2)
    return st.summarize(trades, days), st.deflated_sharpe(st.daily_pnl(trades, days).to_numpy(), n_trials=1), real, matched


def test_injected_edge_is_detected(mnq):
    summary, dsr, real, matched = _run(mnq, open_drive=0.25)
    assert summary["t_stat"] > 3 and summary["net_pnl"] > 0
    assert dsr["dsr"] > 0.95
    assert real.pass_rate > matched.pass_rate + 0.20
    assert real.ev_per_attempt > matched.ev_per_attempt


def test_no_edge_is_not_mistaken_for_edge(mnq):
    summary, dsr, real, matched = _run(mnq, open_drive=0.0)
    assert summary["t_stat"] < 2.5
    assert dsr["dsr"] < 0.95
    assert real.pass_rate < matched.pass_rate + 0.20
