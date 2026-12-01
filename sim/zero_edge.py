"""Zero-edge baseline: the random-entry strategy run through the same engine, costs and prop simulator.

Passing an evaluation is NOT proof of edge: a coin-flip strategy passes a meaningful share of the time
(see docs/REFERENCE_NOTES.md, prop-firm-zero-edge). Every result in the research report is shown next to
this baseline and next to the matched (direction-flipped) baseline from sim/prop_sim.py.
"""
from __future__ import annotations

import pandas as pd

from config.loader import Costs, Instrument
from research.backtest.bars import Bars
from research.backtest.engine import EngineConfig, run_backtest
from research.strategies import build_strategy


def random_entry_trades(bars: Bars, instrument: Instrument, costs: Costs, params: dict,
                        engine_cfg: EngineConfig | None = None) -> pd.DataFrame:
    strat = build_strategy("random_entry", params, instrument)
    return run_backtest(bars, strat, costs, engine_cfg).trades


def analytic_static_pass_rate(max_drawdown: float, profit_target: float) -> float:
    """Gambler's-ruin ceiling for a fair, cost-free bet against a STATIC drawdown: D / (D + T).
    Trailing drawdowns, costs, consistency rules and minimum days all push the real number lower."""
    return max_drawdown / (max_drawdown + profit_target)
