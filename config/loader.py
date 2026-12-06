"""Typed config loading. Every tunable lives in YAML under config/; nothing is hardcoded in code."""
from __future__ import annotations

from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any

import yaml

CONFIG_DIR = Path(__file__).resolve().parent
ROOT = CONFIG_DIR.parent

DRAWDOWN_TYPES = {"intraday_trailing", "eod_trailing", "static"}
DRAWDOWN_LOCKS = {"none", "at_start_balance"}
READINGS = ("strict", "generous")


class ConfigError(ValueError):
    pass


def resolve(path: str | Path) -> Path:
    p = Path(path)
    return p if p.is_absolute() else ROOT / p


def load_yaml(path: str | Path) -> dict:
    with open(resolve(path), "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _build(cls, d: dict, where: str):
    names = {f.name for f in fields(cls)}
    unknown = set(d) - names
    if unknown:
        raise ConfigError(f"{where}: unknown keys {sorted(unknown)}")
    try:
        return cls(**d)
    except TypeError as e:
        raise ConfigError(f"{where}: {e}") from e


# ---------------------------------------------------------------- instruments
@dataclass(frozen=True)
class Instrument:
    symbol: str
    name: str
    exchange: str
    tick_size: float
    tick_value: float
    is_micro: bool
    roll_months: tuple[str, ...]
    rth_start: str
    rth_end: str
    timezone: str = "America/Chicago"
    globex_open: str = "17:00"
    globex_close: str = "16:00"

    @property
    def point_value(self) -> float:
        return self.tick_value / self.tick_size

    def round_to_tick(self, price: float) -> float:
        return round(round(price / self.tick_size) * self.tick_size, 10)


def load_instruments(path: str | Path = "config/instruments.yaml") -> dict[str, Instrument]:
    raw = load_yaml(path)
    defaults = raw.get("defaults", {})
    out = {}
    for sym, d in raw["instruments"].items():
        d = {**defaults, **d, "symbol": sym}
        d["roll_months"] = tuple(d["roll_months"])
        inst = _build(Instrument, d, f"instrument {sym}")
        if inst.tick_size <= 0 or inst.tick_value <= 0:
            raise ConfigError(f"instrument {sym}: tick_size and tick_value must be > 0")
        out[sym] = inst
    return out


# ---------------------------------------------------------------------- costs
@dataclass(frozen=True)
class Costs:
    commission_per_contract_round_turn: float
    slippage_ticks_per_side: float
    target_slippage_ticks: float = 0
    limit_requires_trade_through_ticks: float = 0

    def __post_init__(self):
        for f in fields(self):
            if getattr(self, f.name) < 0:
                raise ConfigError(f"costs.{f.name} must be >= 0")


def load_costs(symbol: str | None = None, path: str | Path = "config/costs.yaml") -> Costs:
    raw = dict(load_yaml(path))
    overrides = raw.pop("overrides", {}) or {}
    if symbol and symbol in overrides:
        raw.update(overrides[symbol])
    return _build(Costs, raw, "costs")


# ---------------------------------------------------------------------- firms
@dataclass(frozen=True)
class AccountRules:
    """Rules for one account stage (evaluation or funded)."""
    max_drawdown: float
    drawdown_type: str
    profit_target: float | None = None
    drawdown_lock: str = "none"
    drawdown_lock_offset: float = 0.0
    eod_breach_check: str = "intraday"
    daily_loss_limit: float | None = None
    daily_loss_action: str = "fail"
    consistency_pct: float | None = None
    min_trading_days: int = 0
    max_contracts: int | None = None
    max_contracts_unit: str = "unconfirmed"
    micros_per_mini: int = 10
    max_trades_per_day: int | None = None
    time_limit_days: int | None = None
    flatten_by: str | None = None
    # contract limit that grows with end-of-day profit (0 = fixed limit)
    scale_contracts_per_step: int = 0
    scale_profit_step: float | None = None
    scale_max_contracts: int | None = None
    # funded-only payout policy
    profit_split: float = 1.0
    payout_min_balance_buffer: float = 0.0
    payout_min_amount: float = 0.0
    payout_max_amount: float | None = None
    payout_min_trading_days: int = 0
    payout_every_n_days: int = 1
    payout_min_profitable_days: int = 0        # profitable days needed since the last payout ...
    payout_profitable_day_min: float = 0.0     # ... where a profitable day is one with at least this net profit
    payout_consistency_basis: str = "total"    # total = best day vs all profit to date; cycle = vs profit since the last payout

    def __post_init__(self):
        if self.payout_consistency_basis not in {"total", "cycle"}:
            raise ConfigError("payout_consistency_basis must be total or cycle")
        if self.drawdown_type not in DRAWDOWN_TYPES:
            raise ConfigError(f"drawdown_type must be one of {sorted(DRAWDOWN_TYPES)}, got {self.drawdown_type!r}")
        if self.drawdown_lock not in DRAWDOWN_LOCKS:
            raise ConfigError(f"drawdown_lock must be one of {sorted(DRAWDOWN_LOCKS)}")
        if self.eod_breach_check not in {"intraday", "eod"}:
            raise ConfigError("eod_breach_check must be intraday or eod")
        if self.daily_loss_action not in {"fail", "pause"}:
            raise ConfigError("daily_loss_action must be fail or pause")
        if self.max_contracts_unit not in {"minis", "micros", "unconfirmed"}:
            raise ConfigError("max_contracts_unit must be minis, micros or unconfirmed")
        if self.max_drawdown <= 0:
            raise ConfigError("max_drawdown must be > 0")
        if self.consistency_pct is not None and not (0 < self.consistency_pct <= 1):
            raise ConfigError("consistency_pct must be in (0, 1]")

    def contract_limit(self, is_micro: bool, eod_profit: float = 0.0) -> int | None:
        """Max contracts of this instrument. 'unconfirmed' is read the strict way (limit applies as-is).
        `eod_profit` = profit at the last session close, for limits that scale with profit."""
        if self.max_contracts is None:
            return None
        n = self.max_contracts
        if self.scale_contracts_per_step and self.scale_profit_step and eod_profit > 0:
            n += self.scale_contracts_per_step * int(eod_profit // self.scale_profit_step)
            if self.scale_max_contracts is not None:
                n = min(n, max(self.scale_max_contracts, self.max_contracts))
        if self.max_contracts_unit == "minis" and is_micro:
            return n * self.micros_per_mini
        return n


@dataclass(frozen=True)
class Fees:
    eval_fee: float = 0.0
    eval_fee_sale: float | None = None     # promotional price, for reference only
    eval_fee_regular: float | None = None  # list price, for reference only
    eval_fee_period: str = "one_time"
    trading_days_per_month: int = 21
    reset_fee: float | None = None
    activation_fee: float = 0.0

    def __post_init__(self):
        if self.eval_fee_period not in {"monthly", "one_time"}:
            raise ConfigError("eval_fee_period must be monthly or one_time")

    def eval_cost(self, trading_days_used: int) -> float:
        """Fee paid for one evaluation attempt that lasted this many trading days."""
        if self.eval_fee_period == "one_time":
            return self.eval_fee
        months = max(1, -(-int(trading_days_used) // self.trading_days_per_month))
        return self.eval_fee * months


@dataclass(frozen=True)
class FirmProfile:
    id: str
    firm: str
    plan: str
    verified: Any
    account_size: float
    evaluation: AccountRules
    fees: Fees
    funded: AccountRules | None = None
    checked: str | None = None
    payout_hold_rule: dict | None = None
    # Rules the firm has not confirmed: {AccountRules field: {"strict": value, "generous": value}}.
    # The simulator reports results under both readings. Delete an entry once the rule is confirmed and
    # put the confirmed value in the evaluation / funded block.
    unknown_rules: dict | None = None

    @property
    def is_verified(self) -> bool:
        return self.verified is True

    def reading(self, generous=()) -> "FirmProfile":
        """This profile with every unknown rule set to its strict value, except the rules named in
        `generous`, which take their generous value. `generous` may also be "strict" or "generous" (= all)."""
        unknown = self.unknown_rules or {}
        if generous == "strict":
            generous = ()
        elif generous == "generous":
            generous = tuple(unknown)
        bad = set(generous) - set(unknown)
        if bad:
            raise ConfigError(f"firm {self.id}: {sorted(bad)} are not in unknown_rules")
        if not unknown:
            return self
        values = {k: v["generous" if k in generous else "strict"] for k, v in unknown.items()}
        return replace(self, evaluation=replace(self.evaluation, **values),
                       funded=replace(self.funded, **values) if self.funded is not None else None)


def load_firm(path: str | Path) -> FirmProfile:
    raw = dict(load_yaml(path))
    where = f"firm {raw.get('id', path)}"
    ev = _build(AccountRules, raw.pop("evaluation"), where + ".evaluation")
    if ev.profit_target is None or ev.profit_target <= 0:
        raise ConfigError(f"{where}: evaluation.profit_target must be > 0")
    fees = _build(Fees, raw.pop("fees", {}), where + ".fees")
    funded = raw.pop("funded", None)
    funded = _build(AccountRules, funded, where + ".funded") if funded else None
    firm = _build(FirmProfile, {**raw, "evaluation": ev, "fees": fees, "funded": funded}, where)
    names = {f.name for f in fields(AccountRules)}
    for rule, opts in (firm.unknown_rules or {}).items():
        if rule not in names:
            raise ConfigError(f"{where}: unknown_rules.{rule} is not an account rule")
        if not isinstance(opts, dict) or set(opts) != set(READINGS):
            raise ConfigError(f"{where}: unknown_rules.{rule} needs exactly 'strict' and 'generous' values")
    for r in READINGS:
        try:
            firm.reading(r)          # both readings must be valid rule sets
        except ConfigError as e:
            raise ConfigError(f"{where}: unknown_rules ({r} reading): {e}") from e
    return firm


def load_firms(directory: str | Path = "config/firms", ids: list[str] | None = None) -> dict[str, FirmProfile]:
    out = {}
    for p in sorted(resolve(directory).glob("*.yaml")):
        firm = load_firm(p)
        if firm.id in out:
            raise ConfigError(f"duplicate firm id {firm.id}")
        out[firm.id] = firm
    if ids is not None:
        missing = [i for i in ids if i not in out]
        if missing:
            raise ConfigError(f"unknown firm profiles: {missing}")
        out = {i: out[i] for i in ids}
    return out
