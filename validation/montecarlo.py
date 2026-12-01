"""Monte Carlo trade reshuffling: how much of a backtest's drawdown and profit is down to trade ORDER and luck.

  shuffle    permute the trades (same trades, different order): the distribution of max drawdown
  bootstrap  resample trades with replacement: also the distribution of total profit
"""
from __future__ import annotations

import numpy as np


def reshuffle(pnl, n_sims: int = 2000, method: str = "bootstrap", seed: int = 0) -> dict:
    x = np.asarray(pnl, dtype=float)
    if method not in {"shuffle", "bootstrap"}:
        raise ValueError("method must be shuffle or bootstrap")
    if len(x) < 2:
        return {"n_trades": int(len(x)), "method": method, "n_sims": 0}
    rng = np.random.default_rng(seed)
    if method == "shuffle":
        sims = rng.permuted(np.tile(x, (n_sims, 1)), axis=1)
    else:
        sims = x[rng.integers(0, len(x), size=(n_sims, len(x)))]
    eq = np.cumsum(sims, axis=1)
    peak = np.maximum.accumulate(np.maximum(eq, 0.0), axis=1)
    mdd = (peak - eq).max(axis=1)
    final = eq[:, -1]
    q = lambda a, p: float(np.percentile(a, p))
    return {
        "n_trades": int(len(x)), "method": method, "n_sims": int(n_sims),
        "final_p05": q(final, 5), "final_p50": q(final, 50), "final_p95": q(final, 95),
        "prob_profit": float(np.mean(final > 0)),
        "mdd_p50": q(mdd, 50), "mdd_p95": q(mdd, 95), "mdd_p99": q(mdd, 99),
    }


def prob_drawdown_exceeds(pnl, limit: float, n_sims: int = 2000, seed: int = 0) -> float:
    """Share of reshuffled orderings whose closed-trade drawdown reaches `limit`."""
    x = np.asarray(pnl, dtype=float)
    if len(x) < 2:
        return float("nan")
    rng = np.random.default_rng(seed)
    eq = np.cumsum(rng.permuted(np.tile(x, (n_sims, 1)), axis=1), axis=1)
    peak = np.maximum.accumulate(np.maximum(eq, 0.0), axis=1)
    return float(np.mean((peak - eq).max(axis=1) >= limit))
