"""Parameter-sensitivity surfaces.

A robust strategy sits on a plateau: neighbouring parameter values give similar results. A lone peak
surrounded by losses is the signature of curve fitting.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def surface(variants: list[tuple[dict, float]], x: str, y: str) -> pd.DataFrame:
    """Pivot (params, metric) pairs into a y-by-x grid, averaging over any other parameters."""
    if not variants:
        return pd.DataFrame()
    df = pd.DataFrame([{x: p[x], y: p[y], "metric": m} for p, m in variants])
    return df.pivot_table(index=y, columns=x, values="metric", aggfunc="mean").sort_index().sort_index(axis=1)


def stability(grid: pd.DataFrame) -> dict:
    """How isolated is the best cell? neighbour_ratio near 1 = plateau; near 0 or negative = spike."""
    if grid.empty:
        return {"best": float("nan"), "neighbour_mean": float("nan"), "neighbour_ratio": float("nan"),
                "frac_positive": float("nan"), "cells": 0}
    a = grid.to_numpy(dtype=float)
    i, j = np.unravel_index(np.nanargmax(a), a.shape)
    nb = [a[r, c] for r in range(max(0, i - 1), min(a.shape[0], i + 2))
          for c in range(max(0, j - 1), min(a.shape[1], j + 2)) if (r, c) != (i, j) and np.isfinite(a[r, c])]
    best = float(a[i, j])
    nb_mean = float(np.mean(nb)) if nb else float("nan")
    return {"best": best, "best_x": grid.columns[j], "best_y": grid.index[i], "neighbour_mean": nb_mean,
            "neighbour_ratio": float(nb_mean / best) if best > 0 and nb else float("nan"),
            "frac_positive": float(np.mean(a[np.isfinite(a)] > 0)), "cells": int(np.isfinite(a).sum())}
