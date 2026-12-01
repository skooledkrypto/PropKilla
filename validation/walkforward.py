"""Holdout split and walk-forward optimisation.

Every parameter variant is backtested once over the research period. Because strategies are causal and
positions are never carried across sessions, a variant's trades on a given day are the same whether or not
later days exist, so the per-fold "optimise on train, trade on test" step can be done by slicing each
variant's trades by trading day. (With hold_overnight=true that shortcut is not valid and is refused.)

The HOLDOUT (the last holdout_frac of days) is cut off before anything else and is never used for
selection. The runner only touches it when explicitly told to.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import product

import numpy as np
import pandas as pd

from config.loader import Costs, Instrument
from research.backtest.bars import Bars
from research.backtest.engine import EngineConfig, empty_trades, run_backtest
from research.strategies import build_strategy
from validation.stats import daily_pnl, sharpe


def expand_grid(base: dict, grid: dict | None) -> list[dict]:
    if not grid:
        return [dict(base)]
    keys = list(grid)
    unknown = [k for k in keys if k not in base]
    if unknown:
        raise ValueError(f"grid keys not in params: {unknown}")
    return [{**base, **dict(zip(keys, combo))} for combo in product(*(grid[k] for k in keys))]


def split_holdout(days, holdout_frac: float) -> tuple[np.ndarray, np.ndarray]:
    days = np.asarray(days)
    if not 0 <= holdout_frac < 1:
        raise ValueError("holdout_frac must be in [0, 1)")
    k = int(round(len(days) * (1 - holdout_frac)))
    return days[:k], days[k:]


def make_folds(days, train_days: int, test_days: int, step_days: int | None = None,
               anchored: bool = False) -> list[tuple[np.ndarray, np.ndarray]]:
    """Rolling (or anchored/expanding) folds: train on `train_days`, then test on the next `test_days`."""
    days = np.asarray(days)
    step = step_days or test_days
    folds, start = [], 0
    while start + train_days + test_days <= len(days):
        tr0 = 0 if anchored else start
        folds.append((days[tr0:start + train_days], days[start + train_days:start + train_days + test_days]))
        start += step
    return folds


@dataclass
class Variant:
    params: dict
    trades: pd.DataFrame
    daily: pd.Series           # net P&L per research day


@dataclass
class WalkForwardResult:
    oos_trades: pd.DataFrame
    oos_days: np.ndarray
    folds: list[dict]
    variants: list[Variant]
    grid_keys: list[str] = field(default_factory=list)

    @property
    def n_variants(self) -> int:
        return len(self.variants)

    def returns_matrix(self) -> np.ndarray:
        """T x N daily P&L matrix over the research period (input to PBO)."""
        return np.column_stack([v.daily.to_numpy() for v in self.variants])

    def variant_sharpes(self) -> np.ndarray:
        return np.array([sharpe(v.daily) for v in self.variants])


def _score(daily: np.ndarray, n_trades: int, metric: str, min_trades: int) -> float:
    if n_trades < min_trades:
        return -np.inf
    if metric == "net_pnl":
        return float(daily.sum())
    if metric == "sharpe":
        return sharpe(daily)
    raise ValueError(f"unknown selection metric {metric!r}")


def walk_forward(bars: Bars, strategy_name: str, base_params: dict, grid: dict | None, instrument: Instrument,
                 costs: Costs, engine_cfg: EngineConfig, research_days, train_days: int, test_days: int,
                 step_days: int | None = None, anchored: bool = False, metric: str = "sharpe",
                 min_train_trades: int = 10) -> WalkForwardResult:
    if engine_cfg.hold_overnight:
        raise ValueError("walk_forward requires hold_overnight=false (see module docstring)")
    research_days = np.asarray(research_days)
    rbars = bars.slice_days(research_days)
    variants = []
    for params in expand_grid(base_params, grid):
        trades = run_backtest(rbars, build_strategy(strategy_name, params, instrument), costs, engine_cfg).trades
        variants.append(Variant(params, trades, daily_pnl(trades, research_days)))

    folds_out, oos_parts, oos_days = [], [], []
    for k, (tr, te) in enumerate(make_folds(research_days, train_days, test_days, step_days, anchored)):
        tr_set, te_set = set(tr.tolist()), set(te.tolist())
        scores = []
        for v in variants:
            n_tr = int(v.trades["trading_day"].isin(tr_set).sum()) if len(v.trades) else 0
            scores.append(_score(v.daily.loc[tr].to_numpy(), n_tr, metric, min_train_trades))
        best = int(np.argmax(scores))
        chosen = variants[best]
        if not np.isfinite(scores[best]):
            folds_out.append({"fold": k, "train": (int(tr[0]), int(tr[-1])), "test": (int(te[0]), int(te[-1])),
                              "params": None, "is_score": None, "oos_net": 0.0, "oos_trades": 0,
                              "note": "no variant had enough training trades; stood aside"})
            oos_days.extend(te.tolist())
            continue
        part = chosen.trades[chosen.trades["trading_day"].isin(te_set)] if len(chosen.trades) else empty_trades()
        oos_parts.append(part)
        oos_days.extend(te.tolist())
        folds_out.append({"fold": k, "train": (int(tr[0]), int(tr[-1])), "test": (int(te[0]), int(te[-1])),
                          "params": {g: chosen.params[g] for g in (grid or {})}, "is_score": float(scores[best]),
                          "oos_net": float(part["net_pnl"].sum()) if len(part) else 0.0, "oos_trades": int(len(part))})
    parts = [p for p in oos_parts if len(p)]
    oos = pd.concat(parts, ignore_index=True) if parts else empty_trades()
    if len(oos):
        oos["trade_id"] = np.arange(1, len(oos) + 1)
    return WalkForwardResult(oos, np.array(sorted(set(oos_days)), dtype=np.int64), folds_out, variants,
                             list(grid or {}))
