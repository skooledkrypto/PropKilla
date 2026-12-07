"""Prop-rules simulator: replays trade lists (with intra-trade excursions) against a firm profile.

Inputs are the backtest engine's trades. Equity is checked INSIDE each trade (MAE / MFE / intra-trade
drawdown), not just at the close, because trailing-drawdown accounts die on excursions.

Monte Carlo resamples whole trading days (blocks of consecutive days if block_days > 1), including days
with no trades, so intraday structure and trade frequency are preserved.

Outputs per firm profile: pass %, blow %, timeout %, expected evaluation cost per attempt, expected cost
per pass, expected funded payouts and EV per attempt.

ZERO-EDGE BASELINES
  * matched baseline (`flip_pool`): the same days with every trade's direction flipped, pooled with the
    originals. Gross expectancy is exactly zero; size, frequency, volatility and costs are unchanged.
  * random-entry baseline: sim/zero_edge.py runs the random-entry strategy through the same engine.
A strategy's pass rate means nothing until it is compared with these.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from config.loader import AccountRules, FirmProfile
from risk.rules import BREACH_DAILY_LOSS, BREACH_DRAWDOWN, OK, AccountTracker

# columns of a day's trade array
GROSS, COMM, MAE, MFE, DD, RU, QTY, HOLD, RISK = range(9)
N_COLS = 9
PASS, BLOW, TIMEOUT = "pass", "blow", "timeout"


@dataclass(frozen=True)
class Overlay:
    """The bot's own risk rules, applied on top of the firm's (mirrors the live kill switch)."""
    stop_when_target_reached: bool = True     # stop trading for the day once the pass conditions are met
    daily_profit_cap_pct_of_target: float | None = None   # stop for the day after this much profit
    daily_loss_stop: float | None = None      # stop for the day after losing this much (USD)
    drawdown_buffer: float = 0.0              # stop for the day when room to the floor falls below this
    daily_profit_cap_usd: float | None = None # stop for the day after this much profit (USD; both stages)
    payout_reserve: float = 0.0               # funded: profit above the start balance the bot leaves in the account
    risk_per_trade_usd: float | None = None   # size each trade so a stop-out (slippage and commission included) costs at
                                              # most this; trades that exceed it at 1 contract are skipped. Size is then
                                              # clipped to the stage's contract limit. None = trade the pool's own size.


@dataclass
class Attempt:
    outcome: str
    days: int
    profit: float
    fail_reason: str | None = None
    trades: int = 0
    clipped: int = 0
    skipped: int = 0
    payout_count: int = 0
    dipped: bool = False        # equity was at or below the floor inside a trade (a hard fail unless eod_breach_check = eod)
    qty_sum: float = 0.0        # contracts summed over trades taken
    risk_skipped: int = 0       # trades skipped because 1 contract already exceeded the per-trade risk cap


def build_day_pool(trades: pd.DataFrame, all_days) -> list[np.ndarray]:
    """One float array per trading day (rows = trades in time order). Days with no trades get an empty array."""
    all_days = [int(d) for d in all_days]
    pool = {d: [] for d in all_days}
    if len(trades):
        t = trades.sort_values("entry_time")
        if "stop_risk_usd" not in t.columns:
            t = t.assign(stop_risk_usd=np.nan)
        arr = t[["gross_pnl", "commission", "mae_usd", "mfe_usd", "intra_dd_usd", "intra_ru_usd", "qty",
                 "hold_seconds", "stop_risk_usd"]].to_numpy(dtype=float)
        for d, row in zip(t["trading_day"].to_numpy(), arr):
            if int(d) not in pool:
                raise ValueError(f"trade on day {d} which is not in all_days")
            pool[int(d)].append(row)
    return [np.array(pool[d], dtype=float).reshape(-1, N_COLS) for d in all_days]


def flip_day(day: np.ndarray) -> np.ndarray:
    """Same trades with the direction reversed: gross flips sign, MAE<->MFE, drawdown<->run-up. Costs stay."""
    out = day.copy()
    if len(day):
        out[:, GROSS] = -day[:, GROSS]
        out[:, MAE] = -day[:, MFE]
        out[:, MFE] = -day[:, MAE]
        out[:, DD] = day[:, RU]
        out[:, RU] = day[:, DD]
    return out


def flip_pool(pool: list[np.ndarray]) -> list[np.ndarray]:
    """Matched zero-edge pool: the original days plus their mirror images."""
    return list(pool) + [flip_day(d) for d in pool]


def simulate_account(day_seq, rules: AccountRules, start_balance: float, is_micro: bool,
                     overlay: Overlay = Overlay(), stage: str = "evaluation",
                     max_days: int | None = None) -> tuple[Attempt, AccountTracker, float]:
    """Run one account through a sequence of days. Returns (attempt, tracker, payouts_to_trader)."""
    acct = AccountTracker(rules, start_balance)
    risk_cap = overlay.risk_per_trade_usd
    qty_sum, risk_skipped = 0.0, 0
    cap = None
    if overlay.daily_profit_cap_pct_of_target is not None and rules.profit_target:
        cap = overlay.daily_profit_cap_pct_of_target * rules.profit_target
    if overlay.daily_profit_cap_usd is not None:
        cap = overlay.daily_profit_cap_usd if cap is None else min(cap, overlay.daily_profit_cap_usd)
    n_payouts = 0
    cycle_start = 0          # index into acct.day_profits where the current payout cycle began
    horizon = max_days if max_days is not None else 10 ** 9
    if rules.time_limit_days is not None:
        horizon = min(horizon, rules.time_limit_days)
    n_days = n_trades = clipped = skipped = 0
    payouts = 0.0
    last_payout_day = 0

    for day in day_seq:
        if n_days >= horizon:
            break
        n_days += 1
        # the contract limit may grow with profit at the last close (balance left in the account, after payouts)
        limit = rules.contract_limit(is_micro, acct.balance - acct.start)
        for row in day:
            if not acct.can_trade():
                skipped += 1
                continue
            # the bot's own stops (kill-switch overlay)
            if cap is not None and acct.day_pnl >= cap:
                skipped += 1
                continue
            if overlay.daily_loss_stop is not None and acct.day_pnl <= -overlay.daily_loss_stop:
                skipped += 1
                continue
            if overlay.drawdown_buffer and acct.room <= overlay.drawdown_buffer:
                skipped += 1
                continue
            # Stop for the day once the pass conditions will be met at today's close. Today only counts as a
            # trading day if a trade was already taken today; otherwise an account that reached the target
            # early would never trade its last required day and would time out.
            if (stage == "evaluation" and overlay.stop_when_target_reached
                    and acct.profit >= acct.required_profit()
                    and acct.days_traded + (1 if acct._traded_today else 0) >= rules.min_trading_days):
                skipped += 1
                continue
            scale, qty = 1.0, row[QTY]
            if risk_cap is not None:
                unit = row[RISK] / row[QTY]                 # stop-out cost of one contract
                if not unit > 0:
                    raise ValueError("risk sizing needs stop_risk_usd on every trade")
                qty = float(int(risk_cap // unit))
                if qty < 1:
                    risk_skipped += 1
                    skipped += 1
                    continue
                scale = qty / row[QTY]
            if limit is not None and qty > limit:
                scale *= limit / qty
                qty = float(limit)
                clipped += 1
            qty_sum += qty
            n_trades += 1
            status = acct.on_trade((row[GROSS] - row[COMM]) * scale, row[MAE] * scale, row[MFE] * scale,
                                   row[DD] * scale)
            if status in (BREACH_DRAWDOWN, BREACH_DAILY_LOSS):
                break
        acct.end_day()
        if acct.failed:
            return (Attempt(BLOW, n_days, acct.profit, acct.fail_reason, n_trades, clipped, skipped, n_payouts,
                            acct.intraday_dips > 0, qty_sum, risk_skipped), acct, payouts)
        if stage == "evaluation":
            if acct.passed():
                return (Attempt(PASS, n_days, acct.profit, None, n_trades, clipped, skipped, 0,
                                acct.intraday_dips > 0, qty_sum, risk_skipped), acct, payouts)
        else:
            if (acct.days_traded >= rules.payout_min_trading_days
                    and acct.days_traded - last_payout_day >= rules.payout_every_n_days):
                cycle = acct.day_profits[cycle_start:]
                cycle_profit = float(sum(cycle))
                good_days = sum(1 for d in cycle if d >= rules.payout_profitable_day_min - 1e-9)
                avail = acct.balance - acct.start - rules.payout_min_balance_buffer - overlay.payout_reserve
                if rules.payout_max_amount is not None:
                    avail = min(avail, rules.payout_max_amount)
                if rules.consistency_pct is None:
                    consistent = True
                elif rules.payout_consistency_basis == "cycle":
                    consistent = cycle_profit > 0 and max(cycle, default=0.0) <= rules.consistency_pct * cycle_profit + 1e-9
                else:
                    consistent = acct.consistency_ok()
                if (avail >= max(rules.payout_min_amount, 0.01) and consistent
                        and good_days >= rules.payout_min_profitable_days
                        and (rules.payout_min_profitable_days == 0 or cycle_profit > 0)):
                    acct.withdraw(avail)
                    payouts += avail * rules.profit_split
                    n_payouts += 1
                    last_payout_day = acct.days_traded
                    cycle_start = len(acct.day_profits)
    return (Attempt(TIMEOUT, n_days, acct.profit, None, n_trades, clipped, skipped, n_payouts,
                    acct.intraday_dips > 0, qty_sum, risk_skipped), acct, payouts)


def _sample_days(pool: list[np.ndarray], n: int, rng: np.random.Generator, block_days: int) -> list[np.ndarray]:
    m = len(pool)
    if block_days <= 1:
        return [pool[k] for k in rng.integers(0, m, size=n)]
    out: list[np.ndarray] = []
    while len(out) < n:
        s = int(rng.integers(0, m))
        out.extend(pool[(s + k) % m] for k in range(block_days))
    return out[:n]


@dataclass
class PropSimResult:
    firm_id: str
    n_sims: int
    pass_rate: float
    blow_rate: float
    timeout_rate: float
    pass_rate_ci95: tuple[float, float]
    avg_days_to_pass: float
    avg_days_per_attempt: float
    exp_eval_cost: float            # fees per attempt
    cost_per_pass: float            # fees spent per funded account obtained (inf if it never passes)
    funded_payout_mean: float       # trader's share, per funded account, over the funded horizon
    funded_blow_rate: float
    funded_any_payout_rate: float   # share of funded accounts that received at least one payout
    funded_payout_count_mean: float
    ev_per_attempt: float           # pass_rate * (funded payouts - activation fee) - eval cost
    blow_reasons: dict
    trades_clipped: int
    pool_days: int
    pool_trades: int
    horizon_days: int = 0
    median_days_to_pass: float = float("nan")
    pass_within: dict | None = None          # {days: share of ALL attempts that passed within that many trading days}
    eval_dip_rate: float = 0.0               # share of attempts with an intraday dip to or below the floor (these FAIL when
                                             # eod_breach_check = intraday; information only when it is eod)
    pass_rate_no_dip: float = 0.0            # share of attempts that passed without any such dip (= the pass rate if a dip failed the account)
    funded_dip_rate: float = 0.0
    avg_qty_eval: float = float("nan")       # average contracts per trade taken
    avg_qty_funded: float = float("nan")
    funded_clip_rate: float = 0.0            # share of funded trades cut by the funded contract limit
    risk_skip_rate: float = 0.0              # share of evaluation trade opportunities skipped by the per-trade risk cap
    funded_profit_mean: float = 0.0          # mean account profit (before the split, payouts included) per funded account

    def to_dict(self) -> dict:
        return asdict(self)


def monte_carlo(pool: list[np.ndarray], firm: FirmProfile, is_micro: bool, n_sims: int = 2000,
                horizon_days: int = 60, funded_horizon_days: int = 60, seed: int = 0,
                overlay: Overlay = Overlay(), block_days: int = 1) -> PropSimResult:
    if not pool:
        raise ValueError("empty day pool")
    rng = np.random.default_rng(seed)
    outcomes = {PASS: 0, BLOW: 0, TIMEOUT: 0}
    reasons: dict[str, int] = {}
    days_pass, days_all, cost, clipped = [], [], 0.0, 0
    dips = pass_no_dip = 0
    e_qty = e_tr = e_rskip = e_skip = 0.0
    for _ in range(n_sims):
        att, _, _ = simulate_account(_sample_days(pool, horizon_days, rng, block_days), firm.evaluation,
                                     firm.account_size, is_micro, overlay, "evaluation", horizon_days)
        outcomes[att.outcome] += 1
        days_all.append(att.days)
        clipped += att.clipped
        cost += firm.fees.eval_cost(att.days)
        dips += att.dipped
        e_qty, e_tr, e_rskip, e_skip = e_qty + att.qty_sum, e_tr + att.trades, e_rskip + att.risk_skipped, e_skip + att.skipped
        if att.outcome == PASS:
            days_pass.append(att.days)
            pass_no_dip += not att.dipped
        elif att.outcome == BLOW:
            reasons[att.fail_reason] = reasons.get(att.fail_reason, 0) + 1

    funded_mean = funded_blow = any_pay = n_pay = 0.0
    f_dip = f_qty = f_tr = f_clip = f_profit = 0.0
    if firm.funded is not None:
        pay, blows, counts = [], 0, []
        for _ in range(n_sims):
            att, _, p = simulate_account(_sample_days(pool, funded_horizon_days, rng, block_days), firm.funded,
                                         firm.account_size, is_micro, overlay, "funded", funded_horizon_days)
            pay.append(p)
            counts.append(att.payout_count)
            blows += att.outcome == BLOW
            f_dip, f_qty, f_tr, f_clip, f_profit = (f_dip + att.dipped, f_qty + att.qty_sum, f_tr + att.trades,
                                                    f_clip + att.clipped, f_profit + att.profit)
        funded_mean, funded_blow = float(np.mean(pay)), blows / n_sims
        any_pay, n_pay = float(np.mean(np.array(counts) > 0)), float(np.mean(counts))

    p = outcomes[PASS] / n_sims
    se = np.sqrt(max(p * (1 - p), 1e-12) / n_sims)
    exp_cost = cost / n_sims
    return PropSimResult(
        firm_id=firm.id, n_sims=n_sims, pass_rate=p, blow_rate=outcomes[BLOW] / n_sims,
        timeout_rate=outcomes[TIMEOUT] / n_sims,
        pass_rate_ci95=(max(0.0, p - 1.96 * se), min(1.0, p + 1.96 * se)),
        avg_days_to_pass=float(np.mean(days_pass)) if days_pass else float("nan"),
        avg_days_per_attempt=float(np.mean(days_all)),
        exp_eval_cost=exp_cost,
        cost_per_pass=(exp_cost / p + firm.fees.activation_fee) if p > 0 else float("inf"),
        funded_payout_mean=funded_mean, funded_blow_rate=funded_blow,
        funded_any_payout_rate=any_pay, funded_payout_count_mean=n_pay,
        ev_per_attempt=p * (funded_mean - firm.fees.activation_fee) - exp_cost,
        blow_reasons=reasons, trades_clipped=clipped, pool_days=len(pool),
        pool_trades=int(sum(len(d) for d in pool)),
        horizon_days=horizon_days,
        median_days_to_pass=float(np.median(days_pass)) if days_pass else float("nan"),
        pass_within={int(k): float(np.sum(np.array(days_pass) <= k)) / n_sims for k in (10, 15, 21, 30, 39) if k <= max(horizon_days, 21)},
        eval_dip_rate=dips / n_sims, pass_rate_no_dip=pass_no_dip / n_sims, funded_dip_rate=f_dip / n_sims,
        avg_qty_eval=e_qty / e_tr if e_tr else float("nan"), avg_qty_funded=f_qty / f_tr if f_tr else float("nan"),
        funded_clip_rate=f_clip / f_tr if f_tr else 0.0,
        risk_skip_rate=e_rskip / (e_tr + e_skip) if (e_tr + e_skip) else 0.0,
        funded_profit_mean=f_profit / n_sims,
    )


def replay_history(pool: list[np.ndarray], firm: FirmProfile, is_micro: bool,
                   overlay: Overlay = Overlay()) -> list[Attempt]:
    """Walk the days in their real order, starting a fresh evaluation after each pass or blow."""
    out, i = [], 0
    while i < len(pool):
        att, _, _ = simulate_account(pool[i:], firm.evaluation, firm.account_size, is_micro, overlay, "evaluation")
        out.append(att)
        i += max(att.days, 1)
    return out


def hold_rule_check(trades: pd.DataFrame, rule: dict | None) -> dict | None:
    """Tradeify-style payout rule: share of trades and of profit from trades held longer than N seconds."""
    if not rule or not len(trades):
        return None
    long_held = trades["hold_seconds"] > rule["min_hold_seconds"]
    profit = trades["net_pnl"].clip(lower=0)
    frac_trades = float(long_held.mean())
    frac_profit = float(profit[long_held].sum() / profit.sum()) if profit.sum() > 0 else 0.0
    return {"frac_trades": frac_trades, "frac_profit": frac_profit,
            "ok": frac_trades > rule["min_fraction_of_trades"] and frac_profit > rule["min_fraction_of_profit"]}
