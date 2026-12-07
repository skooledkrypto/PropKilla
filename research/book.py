"""A BOOK: several strategies trading ONE prop account (Round 3, Track A).

The prop simulator replays one trade after another and checks the equity inside each trade. Components of a book
can be in a trade at the same time, so before the simulator sees them:

  1. every trade is sized on its own (per-trade risk, at most the evaluation contract limit);
  2. the COMBINED position limit is enforced in time order: a new trade only gets the contracts still free while
     earlier trades are open (it is cut, or skipped if nothing is free);
  3. trades that overlap in time are merged into one "cluster" row. Its P&L is the sum. Its worst excursion, best
     excursion and intra-trade drawdown are the SUMS of the members': the worst case, as if every open trade were
     at its worst point at the same moment. This overstates drawdown risk when the members are not perfectly
     aligned, which is the conservative side for a trailing-drawdown account.

A cluster's `qty` is the largest number of contracts open at once, so the simulator's per-row limit (the funded
account's smaller, profit-dependent limit) cuts the whole cluster in proportion: a combined position limit.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from research.funnel import sized

SUM_COLS = ("gross_pnl", "commission", "net_pnl", "mae_usd", "mfe_usd", "intra_dd_usd", "intra_ru_usd", "stop_risk_usd")
CLUSTER_COLS = ["trading_day", "entry_time", "exit_time", "qty", "n_trades", "hold_seconds", *SUM_COLS]


def size_components(components: dict[str, pd.DataFrame], risk_usd: float, limit: int) -> pd.DataFrame:
    """Every component's trades at the size its own stop allows, labelled, in one frame."""
    parts = []
    for name, tr in components.items():
        z = sized(tr, risk_usd, limit)
        if len(z):
            parts.append(z.assign(component=name))
    if not parts:
        return pd.DataFrame(columns=["component", "size", "trading_day", "entry_time", "exit_time", *SUM_COLS])
    return pd.concat(parts, ignore_index=True)


def combine(trades: pd.DataFrame, limit: int) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """(clusters, taken, info). `trades` needs entry_time, exit_time, trading_day, size and the P&L columns.
    `taken` = the trades actually taken, after the combined limit (P&L scaled where a trade was cut)."""
    info = {"offered": int(len(trades)), "cut": 0, "skipped": 0, "clusters": 0, "overlapping_trades": 0}
    if not len(trades):
        return pd.DataFrame(columns=CLUSTER_COLS), trades.copy(), info
    t = trades.sort_values(["entry_time", "exit_time"], kind="stable").reset_index(drop=True)
    vals = {c: t[c].to_numpy(dtype=float) for c in SUM_COLS}
    ent, ext, size, day = t["entry_time"].to_numpy(), t["exit_time"].to_numpy(), t["size"].to_numpy(dtype=float), t["trading_day"].to_numpy()
    open_: list[tuple] = []                      # (exit time, contracts) of trades still open
    clusters, cur, keep, scale = [], None, [], []
    for i in range(len(t)):
        open_ = [(x, s) for x, s in open_ if x > ent[i]]
        if not open_ and cur is not None:
            clusters.append(cur)
            cur = None
        room = np.floor(limit - sum(s for _, s in open_))
        if room < 1:
            info["skipped"] += 1
            continue
        q, k = size[i], 1.0
        if q > room:
            k, q = room / q, room
            info["cut"] += 1
        open_.append((ext[i], q))
        conc = sum(s for _, s in open_)
        keep.append(i)
        scale.append(k)
        if cur is None:
            cur = {"trading_day": int(day[i]), "entry_time": ent[i], "exit_time": ext[i], "qty": conc, "n_trades": 1,
                   **{c: vals[c][i] * k for c in SUM_COLS}}
        else:
            cur["exit_time"] = max(cur["exit_time"], ext[i])
            cur["qty"] = max(cur["qty"], conc)
            cur["n_trades"] += 1
            for c in SUM_COLS:
                cur[c] += vals[c][i] * k
    if cur is not None:
        clusters.append(cur)
    cl = pd.DataFrame(clusters, columns=[c for c in CLUSTER_COLS if c != "hold_seconds"])
    cl["hold_seconds"] = (pd.to_datetime(cl["exit_time"]) - pd.to_datetime(cl["entry_time"])).dt.total_seconds()
    taken = t.iloc[keep].copy()
    k = np.asarray(scale)
    for c in SUM_COLS:
        taken[c] = taken[c].to_numpy(dtype=float) * k
    taken["size"] = taken["size"].to_numpy(dtype=float) * k
    info.update(clusters=int(len(cl)), overlapping_trades=int(cl.loc[cl["n_trades"] > 1, "n_trades"].sum()))
    return cl[CLUSTER_COLS], taken.reset_index(drop=True), info


def book(components: dict[str, pd.DataFrame], risk_usd: float, limit: int) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Size every component, apply the combined limit, merge overlapping trades. -> (clusters, taken, info)."""
    return combine(size_components(components, risk_usd, limit), limit)


def common_days(day_lists: list[np.ndarray]) -> np.ndarray:
    """Trading days on which every component's market has data: the union of days inside the shared window."""
    lo, hi = max(int(d[0]) for d in day_lists), min(int(d[-1]) for d in day_lists)
    u = np.unique(np.concatenate([np.asarray(d) for d in day_lists]))
    return u[(u >= lo) & (u <= hi)]


def pick_components(daily: dict[str, pd.Series], order: list[str], max_n: int, max_corr: float) -> tuple[list[str], dict]:
    """Greedy pick in the given order (best first): a component is added only if its daily P&L correlation with
    every component already picked is at or below max_corr. Returns the picks and why the others were left out."""
    picked, left = [], {}
    for name in order:
        if len(picked) >= max_n:
            left[name] = f"book already has {max_n} components"
            continue
        cors = {p: float(np.corrcoef(daily[name].to_numpy(), daily[p].to_numpy())[0, 1]) for p in picked}
        bad = {p: c for p, c in cors.items() if np.isfinite(c) and c > max_corr}
        if bad:
            p, c = max(bad.items(), key=lambda kv: kv[1])
            left[name] = f"daily P&L correlation {c:.2f} with {p} (limit {max_corr})"
        else:
            picked.append(name)
    return picked, left
