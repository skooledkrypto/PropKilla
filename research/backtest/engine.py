"""Event-driven, bar-based backtest engine.

Fill model (deliberately conservative; every number comes from config/costs.yaml):
  * A signal produced on the close of bar i is filled at the OPEN of bar i+1, plus slippage.
  * Stops are checked against each bar's high/low from the entry bar onward. If a bar opens beyond the
    stop, the stop fills at the open (gap), plus slippage.
  * If the stop and the target are both touched in one bar, THE STOP IS ASSUMED TO HIT FIRST.
  * A target (limit) only fills if price trades `limit_requires_trade_through_ticks` beyond it, and fills
    at the limit price (never better), minus `target_slippage_ticks`.
  * Positions are flattened at the open of the first bar at/after `flatten_time`, and never carried
    across sessions unless hold_overnight is true.
  * One position at a time.

Each trade records max adverse / favorable excursion (MAE / MFE) and the worst peak-to-trough swing of
unrealized P&L inside the trade (`intra_dd_usd`), which the prop simulator needs for intraday trailing
drawdown. Within a bar the favorable extreme is assumed to come before the adverse one (worst case).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from config.loader import Costs
from research.backtest.bars import Bars, session_minute

TRADE_COLUMNS = [
    "trade_id", "instrument", "strategy", "side", "qty", "signal_time", "entry_time", "entry_price",
    "exit_time", "exit_price", "exit_reason", "gross_pnl", "commission", "net_pnl",
    "mae_usd", "mfe_usd", "intra_dd_usd", "intra_ru_usd", "bars_held", "hold_seconds", "trading_day",
    "stop_risk_usd",     # loss if the initial stop is hit: stop distance + exit slippage + commission (NaN = no stop)
]


@dataclass
class Signal:
    """Entry request. Stop/target are absolute prices if given, else tick distances from the fill."""
    side: int                       # +1 long, -1 short
    qty: int = 1
    stop_ticks: float | None = None
    target_ticks: float | None = None
    stop_price: float | None = None
    target_price: float | None = None
    max_hold_bars: int | None = None
    tag: str = ""


@dataclass(frozen=True)
class EngineConfig:
    flatten_time: str | None = None   # CT "HH:MM"; None = only the session-end rule applies
    hold_overnight: bool = False
    max_contracts: int | None = None  # signals above this are clipped
    require_stop: bool = True         # reject signals with no protective stop

    @property
    def flatten_smin(self) -> int | None:
        return None if self.flatten_time is None else session_minute(self.flatten_time)


@dataclass
class BacktestResult:
    trades: pd.DataFrame
    signals: int = 0
    rejected: dict = field(default_factory=dict)


def empty_trades() -> pd.DataFrame:
    return pd.DataFrame(columns=TRADE_COLUMNS)


def run_backtest(bars: Bars, strategy, costs: Costs, cfg: EngineConfig | None = None) -> BacktestResult:
    cfg = cfg or EngineConfig()
    inst = bars.instrument
    tick, pv = inst.tick_size, inst.point_value
    slip = costs.slippage_ticks_per_side * tick
    tgt_slip = costs.target_slippage_ticks * tick
    through = costs.limit_requires_trade_through_ticks * tick
    comm = costs.commission_per_contract_round_turn
    O, H, L, C, day, smin = bars.open, bars.high, bars.low, bars.close, bars.day, bars.smin
    n = len(bars)
    flat_smin = cfg.flatten_smin

    strategy.prepare(bars)
    cand = strategy.candidates()
    cand = None if cand is None else np.asarray(cand, dtype=np.int64)

    rows: list[tuple] = []
    rejected: dict[str, int] = {}
    n_signals = 0

    def reject(why: str):
        rejected[why] = rejected.get(why, 0) + 1

    pending: tuple[Signal, int] | None = None   # (signal, signal bar index)
    pos = None                                   # dict while in a position
    exit_next_open = False
    i = 0
    while i < n:
        last_of_day = i == n - 1 or day[i + 1] != day[i]

        # ---- 1. fill a pending entry at this bar's open
        if pending is not None:
            sig, si = pending
            pending = None
            if day[i] != day[si]:
                reject("signal_expired_session_end")
            elif flat_smin is not None and smin[i] >= flat_smin:
                reject("signal_after_flatten_time")
            else:
                qty = int(sig.qty)
                if cfg.max_contracts is not None and qty > cfg.max_contracts:
                    qty = cfg.max_contracts
                    reject("qty_clipped_to_max_contracts")
                entry = O[i] + sig.side * slip
                stop = sig.stop_price if sig.stop_price is not None else (
                    entry - sig.side * sig.stop_ticks * tick if sig.stop_ticks is not None else None)
                target = sig.target_price if sig.target_price is not None else (
                    entry + sig.side * sig.target_ticks * tick if sig.target_ticks is not None else None)
                if stop is not None:
                    stop = inst.round_to_tick(stop)
                if target is not None:
                    target = inst.round_to_tick(target)
                if qty < 1:
                    reject("qty_below_one")
                elif stop is None and cfg.require_stop:
                    reject("no_stop")
                elif stop is not None and (entry - stop) * sig.side <= 0:
                    reject("stop_on_wrong_side_of_fill")
                elif target is not None and (target - entry) * sig.side <= 0:
                    reject("target_on_wrong_side_of_fill")
                else:
                    pos = dict(side=sig.side, qty=qty, entry=entry, stop=stop, target=target, entry_i=i,
                               signal_i=si, max_hold=sig.max_hold_bars, tag=sig.tag,
                               stop0=stop,
                               mae=0.0, mfe=0.0, peak=0.0, trough=0.0, dd=0.0, ru=0.0)

        # ---- 2. manage the open position on this bar
        if pos is not None:
            side, entry, stop, target = pos["side"], pos["entry"], pos["stop"], pos["target"]
            is_entry_bar = pos["entry_i"] == i
            exit_px = None
            reason = None
            exit_at_open = False

            if not is_entry_bar and (exit_next_open or (flat_smin is not None and smin[i] >= flat_smin)):
                exit_px, reason, exit_at_open = O[i] - side * slip, ("signal" if exit_next_open else "flatten_time"), True
            elif not is_entry_bar and stop is not None and (O[i] - stop) * side <= 0:
                exit_px, reason, exit_at_open = O[i] - side * slip, "stop_gap", True
            exit_next_open = False

            if exit_px is None:
                fav = (H[i] - entry) if side > 0 else (entry - L[i])   # best unrealized move this bar (points)
                adv = (L[i] - entry) if side > 0 else (entry - H[i])   # worst
                stop_hit = stop is not None and ((L[i] <= stop) if side > 0 else (H[i] >= stop))
                tgt_hit = target is not None and ((H[i] >= target + through) if side > 0 else (L[i] <= target - through))
                if stop_hit:                       # stop first, even if the target was also touched
                    exit_px, reason = stop - side * slip, "stop"
                    adv = (exit_px - entry) * side
                    if target is not None:
                        fav = min(fav, (target - entry) * side)
                    _excursion(pos, fav, adv, fav_first=True)
                elif tgt_hit:
                    exit_px, reason = target - side * tgt_slip, "target"
                    _excursion(pos, (exit_px - entry) * side, adv, fav_first=False)
                else:
                    _excursion(pos, fav, adv, fav_first=True)
                    held = i - pos["entry_i"] + 1
                    if pos["max_hold"] is not None and held >= pos["max_hold"]:
                        exit_px, reason = C[i] - side * slip, "max_hold"
                    elif last_of_day and not cfg.hold_overnight:
                        exit_px, reason = C[i] - side * slip, "session_end"
                    elif i == n - 1:
                        exit_px, reason = C[i] - side * slip, "end_of_data"
                    elif strategy.exit_signal(i, pos):
                        exit_next_open = True
                    if exit_px is not None:
                        _excursion(pos, (exit_px - entry) * side, (exit_px - entry) * side, fav_first=True)
            else:
                move = (exit_px - entry) * side
                _excursion(pos, move, move, fav_first=True)

            if exit_px is not None:
                q = pos["qty"]
                gross = (exit_px - entry) * side * pv * q
                commission = comm * q
                t_exit = bars.index[i] if exit_at_open else bars.index[i] + pd.Timedelta(minutes=bars.bar_minutes)
                t_entry = bars.index[pos["entry_i"]]
                rows.append((
                    len(rows) + 1, inst.symbol, strategy.name, side, q, bars.index[pos["signal_i"]], t_entry, entry,
                    t_exit, exit_px, reason, gross, commission, gross - commission,
                    pos["mae"] * pv * q, pos["mfe"] * pv * q, pos["dd"] * pv * q, pos["ru"] * pv * q,
                    i - pos["entry_i"] + (0 if exit_at_open else 1), (t_exit - t_entry).total_seconds(),
                    int(day[pos["entry_i"]]),
                    float("nan") if pos["stop0"] is None else (abs(entry - pos["stop0"]) + slip) * pv * q + commission,
                ))
                strategy.on_trade_closed(i, gross - commission)
                pos = None

        # ---- 3. ask the strategy for a new entry on this bar's close
        if pos is None and pending is None and not last_of_day:
            sig = strategy.on_bar(i)
            if sig is not None:
                if sig.side not in (1, -1):
                    raise ValueError(f"signal side must be +1 or -1, got {sig.side}")
                n_signals += 1
                pending = (sig, i)

        # ---- advance; when idle, jump straight to the next candidate bar
        if pos is None and pending is None and cand is not None:
            j = np.searchsorted(cand, i + 1)
            i = int(cand[j]) if j < len(cand) else n
        else:
            i += 1

    trades = pd.DataFrame(rows, columns=TRADE_COLUMNS) if rows else empty_trades()
    return BacktestResult(trades=trades, signals=n_signals, rejected=rejected)


def _excursion(pos: dict, fav: float, adv: float, fav_first: bool) -> None:
    """Update MAE/MFE and the intra-trade drawdown / run-up, in points per contract.

    intra dd (peak -> later trough) uses the worst-case order inside a bar: favorable extreme first.
    intra ru (trough -> later peak) is its mirror image and is what a direction-flipped copy of the
    trade would have suffered; the zero-edge baseline uses it.
    """
    fav = max(fav, adv)
    if fav_first:
        pos["peak"] = max(pos["peak"], fav)
        pos["dd"] = max(pos["dd"], pos["peak"] - adv)
    else:  # adverse extreme first, then the favorable one (target fill bar)
        pos["dd"] = max(pos["dd"], pos["peak"] - adv)
        pos["peak"] = max(pos["peak"], fav)
    # run-up is always measured adverse-first: the worst case for the flipped trade
    pos["trough"] = min(pos["trough"], adv)
    pos["ru"] = max(pos["ru"], fav - pos["trough"])
    pos["mfe"] = max(pos["mfe"], fav)
    pos["mae"] = min(pos["mae"], adv)
