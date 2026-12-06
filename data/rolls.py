"""Continuous-contract construction from per-contract bars.

Input: DataFrame indexed by UTC timestamp with columns [symbol, open, high, low, close, volume], where
symbol is the raw contract code (e.g. MNQZ6, MNQH7, or MNQZ26).

Roll rule (config: data.roll in config/research.yaml):
  * "volume": roll to the most active later contract on the trading day after its daily volume first
    exceeds the current contract's (never rolls back). Falls back to the calendar rule if volume never crosses.
  * "calendar": roll N trading days before the current contract's last day of data. Applied only when that
    contract ends inside the data; a contract still trading on the last day of the data is never rolled early.
Adjustment: "difference" (back-adjust by the price gap at each roll; keeps point P&L correct),
"ratio", or "none" (raw splice; leaves artificial gaps at rolls).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from data import calendar as cal

MONTH_CODES = "FGHJKMNQUVXZ"
_SYM = re.compile(r"^([A-Z0-9]+?)([FGHJKMNQUVXZ])(\d{1,2})$")


class RollError(ValueError):
    pass


def parse_contract(symbol: str, ref_year: int) -> tuple[str, int, int]:
    """Return (root, year, month). One-digit years are resolved to the year nearest ref_year."""
    m = _SYM.match(symbol)
    if not m:
        raise RollError(f"cannot parse contract symbol {symbol!r}")
    root, code, yr = m.group(1), m.group(2), m.group(3)
    month = MONTH_CODES.index(code) + 1
    if len(yr) == 2:
        year = 2000 + int(yr)
    else:
        digit = int(yr)
        base = ref_year - ref_year % 10 + digit
        year = min((base - 10, base, base + 10), key=lambda y: abs(y - ref_year))
    return root, year, month


@dataclass(frozen=True)
class Roll:
    trading_day: int      # ordinal of the first trading day on the new contract
    from_symbol: str
    to_symbol: str
    gap: float            # new - old price at the splice point


def build_continuous(
    df: pd.DataFrame,
    rule: str = "volume",
    adjust: str = "difference",
    calendar_days_before_end: int = 5,
) -> tuple[pd.DataFrame, list[Roll]]:
    if rule not in {"volume", "calendar"}:
        raise RollError("rule must be volume or calendar")
    if adjust not in {"difference", "ratio", "none"}:
        raise RollError("adjust must be difference, ratio or none")
    if df.empty:
        raise RollError("no data")
    df = df[~df["symbol"].str.contains("-", regex=False)].sort_index(kind="stable")  # drop calendar spreads
    df = df.assign(_day=cal.trading_day_ordinals(df.index))
    # One-digit contract years (MESZ6) are resolved against each contract's OWN last bar: a contract cannot
    # expire before it stops trading. Resolving against the first year of the data put 2026 and 2027
    # contracts in 2016 and 2017 on a 5-year download, and the series stopped rolling in December 2025.
    last_ts = df.groupby("symbol").apply(lambda g: g.index.max())

    def key(sym):
        t = last_ts[sym]
        _, y, m = parse_contract(sym, t.year)
        while y * 12 + m < t.year * 12 + t.month - 1:      # expiry before its own last bar: wrong decade
            y += 10
        return y * 12 + m

    symbols = sorted(df["symbol"].unique(), key=key)
    daily_vol = df.groupby(["_day", "symbol"])["volume"].sum().unstack("symbol").reindex(columns=symbols).fillna(0)
    days = daily_vol.index.to_numpy()
    last_day = {s: int(df.loc[df["symbol"] == s, "_day"].max()) for s in symbols}

    # walk the days and decide which contract is "front" on each
    n = len(symbols)
    idx = {sym: k for k, sym in enumerate(symbols)}
    data_end = int(days[-1])
    active = {}
    first = daily_vol.iloc[0]
    cur = idx[first.idxmax()] if first.max() > 0 else 0          # start on the most active contract
    target = None
    for i, day in enumerate(days):
        row = daily_vol.iloc[i]
        if target is not None:
            cur, target = target, None
        # the current contract has no more data (it expired): move to the most active later contract
        while cur < n - 1 and day > last_day[symbols[cur]]:
            later = row[symbols[cur + 1:]]
            cur = idx[later.idxmax()] if later.max() > 0 else cur + 1
        active[int(day)] = symbols[cur]
        if cur < n - 1:
            # Candidate = the most active LATER contract, not simply the next expiry: some markets list thin
            # serial months between the liquid ones (e.g. gold), and volume never migrates into those.
            later = row[symbols[cur + 1:]]
            best = later.idxmax()
            if rule == "volume" and later[best] > row[symbols[cur]]:
                target = idx[best]
            # Calendar rule / fallback: N trading days before the contract's last day of data. Only valid when
            # the contract really ends inside the data. A contract still trading on the last downloaded day
            # has an unknown expiry, and rolling "before the end of the data" would put the tail of every
            # download on a thinly traded back month.
            if target is None and last_day[symbols[cur]] < data_end:
                remaining = int(np.sum((days > day) & (days <= last_day[symbols[cur]])))
                if remaining < calendar_days_before_end and later[best] > 0:
                    target = idx[best]

    act = df["_day"].map(active)
    cont = df[df["symbol"] == act].copy()
    if cont.index.has_duplicates:
        raise RollError("duplicate timestamps within a single contract")

    # rolls and back-adjustment
    rolls: list[Roll] = []
    seg_sym = cont["symbol"].to_numpy()
    change = np.flatnonzero(seg_sym[1:] != seg_sym[:-1]) + 1
    closes = cont["close"].to_numpy(dtype=float)
    adj_add = np.zeros(len(cont))
    adj_mul = np.ones(len(cont))
    for pos in change:
        old_sym, new_sym = seg_sym[pos - 1], seg_sym[pos]
        t_last = cont.index[pos - 1]
        new_rows = df[(df["symbol"] == new_sym) & (df.index <= t_last)]
        # price of the NEW contract at (or just before) the last bar of the OLD segment
        new_px = float(new_rows["close"].iloc[-1]) if len(new_rows) else float(cont["open"].iloc[pos])
        old_px = closes[pos - 1]
        gap = new_px - old_px
        rolls.append(Roll(int(cont["_day"].iloc[pos]), old_sym, new_sym, gap))
        adj_add[:pos] += gap
        adj_mul[:pos] *= new_px / old_px if old_px else 1.0
    px_cols = ["open", "high", "low", "close"]
    if adjust == "difference":
        cont[px_cols] = cont[px_cols].to_numpy(dtype=float) + adj_add[:, None]
    elif adjust == "ratio":
        cont[px_cols] = cont[px_cols].to_numpy(dtype=float) * adj_mul[:, None]
    cont = cont.rename(columns={"symbol": "contract"}).drop(columns="_day")
    return cont, rolls
