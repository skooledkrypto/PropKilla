"""Prop-firm rule maths for one account (evaluation or funded stage).

This is the single Python source of truth for drawdown / daily-loss / consistency logic. The simulator
(sim/prop_sim.py) drives it with trade summaries; the live kill switch in
live/ninjascript/Core/PropRulesKillSwitch.cs mirrors the same rules in C#.

Drawdown types
  static             floor = start - max_drawdown, never moves
  eod_trailing       floor trails the best END-OF-DAY balance
  intraday_trailing  floor trails the best equity seen at any moment, INCLUDING unrealized P&L in a trade
  drawdown_lock = at_start_balance: the floor stops rising at start_balance + drawdown_lock_offset.
A breach is equity <= floor.

Intra-trade checks use three numbers per trade (from the backtest engine):
  mae   worst unrealized P&L (<= 0)        mfe   best unrealized P&L (>= 0)
  dd    worst peak-to-trough swing of unrealized P&L inside the trade (>= -mae)
A trade breaches an intraday-trailing floor if
  (A) balance + mae <= floor as it stood before the trade, or
  (B) dd >= max_drawdown (the trade's own run-up dragged the floor up and the pullback then hit it),
      provided the trough could be at/below the lock level.
(B) places the trough at the trade's MAE, the most pessimistic position consistent with the summary.
"""
from __future__ import annotations

from config.loader import AccountRules

OK, BREACH_DRAWDOWN, BREACH_DAILY_LOSS, PAUSED = "ok", "breach_drawdown", "breach_daily_loss", "paused"


class AccountTracker:
    __slots__ = ("rules", "start", "balance", "peak", "floor", "lock_level", "day_pnl", "day_trades",
                 "paused", "failed", "fail_reason", "days_traded", "day_profits", "_traded_today", "withdrawn",
                 "intraday_dips")

    def __init__(self, rules: AccountRules, start_balance: float):
        self.rules = rules
        self.start = float(start_balance)
        self.balance = float(start_balance)
        self.peak = float(start_balance)
        self.lock_level = (self.start + rules.drawdown_lock_offset) if rules.drawdown_lock == "at_start_balance" else None
        self.floor = self.start - rules.max_drawdown
        self.day_pnl = 0.0
        self.day_trades = 0
        self.paused = False
        self.failed = False
        self.fail_reason = None
        self.days_traded = 0
        self.day_profits: list[float] = []
        self._traded_today = False
        self.withdrawn = 0.0
        self.intraday_dips = 0     # trades whose worst point was at or below the floor. With eod_breach_check = intraday
                                   # (FastPass, Connor 2026-12-06) the first one fails the account.

    # ------------------------------------------------------------------ floor
    def _floor_for_peak(self, peak: float) -> float:
        f = peak - self.rules.max_drawdown
        if self.lock_level is not None and f > self.lock_level:
            f = self.lock_level
        return f

    def _raise_peak(self, equity: float) -> None:
        if equity > self.peak:
            self.peak = equity
            f = self._floor_for_peak(equity)
            if f > self.floor:          # the floor never moves down
                self.floor = f

    @property
    def profit(self) -> float:
        return self.balance + self.withdrawn - self.start

    @property
    def room(self) -> float:
        """Distance from the current balance to the floor."""
        return self.balance - self.floor

    # ------------------------------------------------------------------ trades
    def can_trade(self) -> bool:
        if self.failed or self.paused:
            return False
        mt = self.rules.max_trades_per_day
        return mt is None or self.day_trades < mt

    def on_trade(self, net: float, mae: float | None = None, mfe: float | None = None,
                 dd: float | None = None) -> str:
        """Apply one closed trade (dollars). Returns OK, PAUSED, BREACH_DRAWDOWN or BREACH_DAILY_LOSS.
        Omitted excursions default to the least severe values consistent with the trade's result."""
        r = self.rules
        if mae is None:
            mae = min(net, 0.0)
        if mfe is None:
            mfe = max(net, 0.0)
        if dd is None:
            dd = max(-mae, mfe - net)
        self.day_trades += 1
        self._traded_today = True
        bal = self.balance

        # daily loss limit, checked against the worst point of the trade
        if r.daily_loss_limit is not None and self.day_pnl + min(mae, net) <= -r.daily_loss_limit:
            liquidated = -r.daily_loss_limit - self.day_pnl      # firm flattens at the limit
            if r.daily_loss_action == "fail":
                self.balance = bal + liquidated
                self.day_pnl += liquidated
                return self._fail(BREACH_DAILY_LOSS)
            # "pause": check the drawdown floor on the way down to the limit, then stop for the day
            if self._breaches(bal, liquidated, 0.0, -liquidated):
                return self._fail_at_floor()
            self.balance = bal + liquidated
            self.day_pnl += liquidated
            self.paused = True
            return PAUSED

        if self._breaches(bal, min(mae, net), mfe, dd):
            return self._fail_at_floor()
        if bal + min(mae, net) <= self.floor:      # only reachable when the floor is checked at the close only
            self.intraday_dips += 1

        if r.drawdown_type == "intraday_trailing":
            self._raise_peak(bal + max(mfe, net, 0.0))
        self.balance = bal + net
        self.day_pnl += net
        return OK

    def _breaches(self, bal: float, mae: float, mfe: float, dd: float) -> bool:
        r = self.rules
        if r.drawdown_type == "eod_trailing" and r.eod_breach_check == "eod":
            return False                                   # only the closing balance matters (end_day)
        if bal + mae <= self.floor:                        # (A)
            return True
        if r.drawdown_type == "intraday_trailing" and dd >= r.max_drawdown:      # (B)
            return self.lock_level is None or bal + mae <= self.lock_level
        return False

    def _fail_at_floor(self) -> str:
        self.intraday_dips += 1                    # failed inside the day, not at the close
        self.day_pnl += self.floor - self.balance
        self.balance = self.floor
        return self._fail(BREACH_DRAWDOWN)

    def _fail(self, reason: str) -> str:
        self.failed, self.fail_reason = True, reason
        return reason

    # ------------------------------------------------------------------ days
    def end_day(self) -> str:
        """Close the trading day: update EOD-trailing floor, record the day's P&L, reset daily state."""
        r = self.rules
        status = OK
        if not self.failed:
            if r.drawdown_type == "eod_trailing":
                if self.balance <= self.floor:
                    status = self._fail(BREACH_DRAWDOWN)
                else:
                    self._raise_peak(self.balance)
            if self._traded_today:
                self.days_traded += 1
                self.day_profits.append(self.day_pnl)
        self.day_pnl = 0.0
        self.day_trades = 0
        self.paused = False
        self._traded_today = False
        return status

    # ------------------------------------------------------------------ evaluation target / consistency
    def best_day(self) -> float:
        return max(self.day_profits, default=0.0)

    def consistency_ok(self) -> bool:
        c = self.rules.consistency_pct
        if c is None:
            return True
        return self.profit > 0 and self.best_day() <= c * self.profit + 1e-9

    def required_profit(self) -> float:
        """Profit needed to pass: the target, or more if the best day is too large for the consistency rule."""
        target = self.rules.profit_target or 0.0
        c = self.rules.consistency_pct
        return max(target, self.best_day() / c) if c else target

    def passed(self) -> bool:
        r = self.rules
        if self.failed or r.profit_target is None:
            return False
        return (self.profit >= r.profit_target - 1e-9 and self.days_traded >= r.min_trading_days
                and self.consistency_ok())

    # ------------------------------------------------------------------ funded payouts
    def withdraw(self, amount: float) -> None:
        """Take a payout. The floor does not move, so the cushion shrinks (the conservative reading)."""
        self.balance -= amount
        self.withdrawn += amount
