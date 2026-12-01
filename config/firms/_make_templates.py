"""One-off generator for the UNVERIFIED firm templates. Re-run only to regenerate the templates.

    uv run python config/firms/_make_templates.py
"""
from pathlib import Path

TEMPLATE = """\
# {firm} {plan} - TEMPLATE. EVERY VALUE BELOW IS UNVERIFIED.
# Numbers are rough placeholders so the simulator can run; they were NOT taken from the firm's site.
# Replace each one from the firm's official rules page (and written support confirmation) before trusting any result.
id: {id}
firm: {firm}
plan: {plan}
verified: false
checked: null
account_size: {size}
evaluation:
  profit_target: {target}            # UNVERIFIED
  max_drawdown: {dd}             # UNVERIFIED
  drawdown_type: {ddtype}      # UNVERIFIED - intraday_trailing | eod_trailing | static
  drawdown_lock: at_start_balance   # UNVERIFIED - none | at_start_balance
  drawdown_lock_offset: 0      # UNVERIFIED
  eod_breach_check: intraday   # UNVERIFIED - intraday | eod
  daily_loss_limit: null       # UNVERIFIED
  daily_loss_action: fail      # UNVERIFIED - fail | pause
  consistency_pct: {cons}        # UNVERIFIED
  min_trading_days: {mindays}          # UNVERIFIED
  max_contracts: {maxc}             # UNVERIFIED
  max_contracts_unit: minis    # UNVERIFIED - minis | micros | unconfirmed
  micros_per_mini: 10          # UNVERIFIED
  max_trades_per_day: null     # UNVERIFIED
  time_limit_days: null        # UNVERIFIED
  flatten_by: "15:10"          # UNVERIFIED - America/Chicago
fees:
  eval_fee: {fee}                # UNVERIFIED
  eval_fee_period: {period}     # UNVERIFIED - monthly | one_time
  trading_days_per_month: 21
  reset_fee: null              # UNVERIFIED
  activation_fee: {act}            # UNVERIFIED
funded:                        # UNVERIFIED block
  max_drawdown: {dd}
  drawdown_type: {ddtype}
  drawdown_lock: at_start_balance
  drawdown_lock_offset: 0
  daily_loss_limit: null
  consistency_pct: null
  max_contracts: {maxc}
  profit_split: 0.90
  payout_min_balance_buffer: {dd}
  payout_min_amount: 250
  payout_max_amount: null
  payout_min_trading_days: 5
  payout_every_n_days: 10
"""

TRADEIFY_EXTRA = """\
# Tradeify payout rule from CLAUDE.md (official page, checked 2026-12-01): payouts require >50% of trades
# and >50% of profit from trades held over 10 seconds.
payout_hold_rule:
  min_hold_seconds: 10
  min_fraction_of_trades: 0.5
  min_fraction_of_profit: 0.5
"""

ROWS = [
    dict(id="mffu_50k_template", firm="MFFU", plan="50K (template)", size=50000, target=3000, dd=2000,
         ddtype="eod_trailing", cons=0.50, mindays=2, maxc=5, fee=150, period="monthly", act=0),
    dict(id="fundednext_50k_template", firm="FundedNext Futures", plan="50K (template)", size=50000, target=3000,
         dd=2000, ddtype="eod_trailing", cons=0.40, mindays=1, maxc=5, fee=150, period="one_time", act=0),
    dict(id="tradeify_50k_template", firm="Tradeify", plan="50K (template)", size=50000, target=3000, dd=2000,
         ddtype="eod_trailing", cons=0.40, mindays=1, maxc=5, fee=150, period="monthly", act=0),
]

if __name__ == "__main__":
    here = Path(__file__).parent
    for row in ROWS:
        text = TEMPLATE.format(**row)
        if row["id"].startswith("tradeify"):
            text += TRADEIFY_EXTRA
        (here / f"{row['id']}.yaml").write_text(text, encoding="utf-8")
        print("wrote", row["id"])
