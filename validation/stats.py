"""Performance statistics and Sharpe-ratio significance tests.

Probabilistic / Deflated Sharpe follow Bailey & Lopez de Prado (2012, 2014). All Sharpe ratios here are
PER PERIOD (per trading day), not annualised, unless a function says otherwise. Implemented from the
papers; no code was copied from reference repos (pypbo is AGPL).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import norm

EULER_GAMMA = 0.5772156649015329


def daily_pnl(trades: pd.DataFrame, all_days) -> pd.Series:
    """Net P&L per trading day, with zeros for days without trades."""
    idx = pd.Index([int(d) for d in all_days], name="trading_day")
    if not len(trades):
        return pd.Series(0.0, index=idx)
    s = trades.groupby("trading_day")["net_pnl"].sum()
    return s.reindex(idx, fill_value=0.0).astype(float)


def sharpe(x) -> float:
    x = np.asarray(x, dtype=float)
    if len(x) < 2:
        return 0.0
    sd = x.std(ddof=1)
    return float(x.mean() / sd) if sd > 0 else 0.0


def max_drawdown(pnl) -> float:
    """Largest peak-to-trough drop of the cumulative P&L (a positive number)."""
    eq = np.cumsum(np.asarray(pnl, dtype=float))
    if not len(eq):
        return 0.0
    peak = np.maximum.accumulate(np.r_[0.0, eq])[1:]
    return float(np.max(peak - eq))


def probabilistic_sharpe(sr: float, n: int, skew: float = 0.0, kurt: float = 3.0, sr_benchmark: float = 0.0) -> float:
    """P(true Sharpe > sr_benchmark) given an observed per-period Sharpe over n periods."""
    if n < 3:
        return float("nan")
    denom = 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr
    if denom <= 0:
        return float("nan")
    return float(norm.cdf((sr - sr_benchmark) * np.sqrt(n - 1.0) / np.sqrt(denom)))


def expected_max_sharpe(n_trials: int, sr_std: float) -> float:
    """Expected best Sharpe among n_trials strategies with NO skill, whose Sharpes have std sr_std."""
    if n_trials < 2 or sr_std <= 0:
        return 0.0
    return float(sr_std * ((1 - EULER_GAMMA) * norm.ppf(1 - 1.0 / n_trials)
                           + EULER_GAMMA * norm.ppf(1 - 1.0 / (n_trials * np.e))))


def deflated_sharpe(returns, n_trials: int, trial_sharpe_std: float | None = None) -> dict:
    """Deflated Sharpe Ratio: PSR against the Sharpe you would expect from the best of n_trials no-skill tries.

    trial_sharpe_std: std of per-period Sharpes across the tried variants. If None, the no-skill sampling
    std 1/sqrt(n-1) is used (what the spread would be if every variant were noise).
    """
    x = np.asarray(returns, dtype=float)
    n = len(x)
    sr = sharpe(x)
    if n < 3 or x.std(ddof=1) == 0:
        return {"sharpe": sr, "psr": float("nan"), "dsr": float("nan"), "sr_benchmark": float("nan"),
                "n_obs": n, "n_trials": n_trials}
    z = (x - x.mean()) / x.std(ddof=0)
    skew, kurt = float(np.mean(z ** 3)), float(np.mean(z ** 4))
    if trial_sharpe_std is None or not np.isfinite(trial_sharpe_std) or trial_sharpe_std <= 0:
        trial_sharpe_std = 1.0 / np.sqrt(n - 1.0)
    sr0 = expected_max_sharpe(max(int(n_trials), 1), trial_sharpe_std)
    return {"sharpe": sr, "psr": probabilistic_sharpe(sr, n, skew, kurt, 0.0),
            "dsr": probabilistic_sharpe(sr, n, skew, kurt, sr0), "sr_benchmark": sr0,
            "skew": skew, "kurt": kurt, "n_obs": n, "n_trials": int(n_trials)}


def min_track_record_length(sr: float, skew: float = 0.0, kurt: float = 3.0, sr_benchmark: float = 0.0,
                            prob: float = 0.95) -> float:
    """Periods needed before an observed Sharpe beats sr_benchmark with the given confidence."""
    if sr <= sr_benchmark:
        return float("inf")
    return float(1 + (1 - skew * sr + (kurt - 1) / 4 * sr * sr) * (norm.ppf(prob) / (sr - sr_benchmark)) ** 2)


def summarize(trades: pd.DataFrame, all_days) -> dict:
    """Headline numbers for a trade list. Sharpe is per trading day and annualised (x sqrt(252))."""
    d = daily_pnl(trades, all_days)
    n = len(trades)
    out = {"trades": int(n), "days": int(len(d)), "net_pnl": float(d.sum()),
           "sharpe_daily": sharpe(d), "sharpe_annual": sharpe(d) * np.sqrt(252.0),
           "max_drawdown": max_drawdown(d.to_numpy())}
    if n:
        net = trades["net_pnl"].to_numpy(dtype=float)
        wins, losses = net[net > 0], net[net < 0]
        sd = net.std(ddof=1) if n > 1 else 0.0
        out.update({
            "gross_pnl": float(trades["gross_pnl"].sum()), "costs": float(trades["commission"].sum()),
            "avg_trade": float(net.mean()), "win_rate": float((net > 0).mean()),
            "profit_factor": float(wins.sum() / -losses.sum()) if len(losses) and losses.sum() != 0 else float("inf"),
            "t_stat": float(net.mean() / (sd / np.sqrt(n))) if sd > 0 else 0.0,
            "worst_mae": float(trades["mae_usd"].min()), "worst_intra_dd": float(trades["intra_dd_usd"].max()),
            "trades_per_day": n / max(len(d), 1), "best_day": float(d.max()), "worst_day": float(d.min()),
        })
    else:
        out.update({"gross_pnl": 0.0, "costs": 0.0, "avg_trade": 0.0, "win_rate": float("nan"),
                    "profit_factor": float("nan"), "t_stat": 0.0, "worst_mae": 0.0, "worst_intra_dd": 0.0,
                    "trades_per_day": 0.0, "best_day": 0.0, "worst_day": 0.0})
    return out
