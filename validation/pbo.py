"""Probability of Backtest Overfitting via Combinatorially Symmetric Cross-Validation (CSCV).

Bailey, Borwein, Lopez de Prado, Zhu (2015). Implemented from the paper (pypbo is AGPL: not copied).

Input: a T x N matrix of per-period returns (rows = trading days, columns = strategy variants).
The rows are cut into S blocks. For every way of choosing S/2 blocks as "in sample", pick the variant
with the best in-sample Sharpe and look at where it ranks out of sample. PBO is the share of splits in
which the in-sample winner lands in the bottom half out of sample. ~0.5 means the selection is noise.
"""
from __future__ import annotations

from itertools import combinations

import numpy as np


def _sharpe_cols(m: np.ndarray) -> np.ndarray:
    sd = m.std(axis=0, ddof=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(sd > 0, m.mean(axis=0) / sd, 0.0)


def pbo_cscv(returns: np.ndarray, n_blocks: int = 10, max_splits: int = 2000, seed: int = 0) -> dict:
    m = np.asarray(returns, dtype=float)
    if m.ndim != 2:
        raise ValueError("returns must be a T x N matrix")
    t, n = m.shape
    if n < 2:
        return {"pbo": float("nan"), "n_splits": 0, "n_variants": n, "reason": "need at least 2 variants"}
    if n_blocks % 2:
        raise ValueError("n_blocks must be even")
    if t < n_blocks * 2:
        return {"pbo": float("nan"), "n_splits": 0, "n_variants": n, "reason": "too few periods"}
    blocks = np.array_split(np.arange(t), n_blocks)
    splits = list(combinations(range(n_blocks), n_blocks // 2))
    if len(splits) > max_splits:
        rng = np.random.default_rng(seed)
        splits = [splits[k] for k in rng.choice(len(splits), size=max_splits, replace=False)]
    logits, is_best, oos_of_best = [], [], []
    for chosen in splits:
        mask = np.zeros(t, dtype=bool)
        for b in chosen:
            mask[blocks[b]] = True
        sr_is, sr_oos = _sharpe_cols(m[mask]), _sharpe_cols(m[~mask])
        best = int(np.argmax(sr_is))
        # relative rank of the in-sample winner out of sample, in (0, 1); ties share the average rank
        rank = (np.sum(sr_oos < sr_oos[best]) + 0.5 * (np.sum(sr_oos == sr_oos[best]) - 1) + 1) / (n + 1)
        logits.append(np.log(rank / (1 - rank)))
        is_best.append(sr_is[best])
        oos_of_best.append(sr_oos[best])
    logits = np.array(logits)
    return {"pbo": float(np.mean(logits <= 0)), "n_splits": len(splits), "n_variants": n,
            "median_logit": float(np.median(logits)),
            "mean_is_sharpe_of_winner": float(np.mean(is_best)),
            "mean_oos_sharpe_of_winner": float(np.mean(oos_of_best)),
            "prob_oos_loss": float(np.mean(np.array(oos_of_best) <= 0))}
