# Order-flow data: what it costs (Round 3, Track B)

Checked 2026-12-06 with Databento's **free** cost estimator (`metadata.get_cost`); nothing was downloaded for this
table. Source numbers: `data/orderflow_costs.json`, written by `uv run python -m data.orderflow_costs`.
These are options and prices for Connor's decision, not a decision.

**Headline:** tick data for the two busiest micros is expensive. One month of MNQ trades costs about $33 and one
month of MNQ `tbbo` about $55, so the "1 to 2 months of MNQ" pilot in the instruction would have cost $41 to $67,
not under $8. M2K, MYM and MCL cost 10 to 20 times less. The 1-minute bars we already own cost about $10 per
market for 5 years.

## What the four schemas are

| Schema | What it holds | Aggressor side | Top of book | Use for us |
|---|---|---|---|---|
| `trades` | every trade | yes | no | delta, cumulative delta, trade-count imbalance, large trades |
| `tbbo` | every trade plus the best bid and ask just **before** it | yes | at trade times only | everything in `trades`, plus book imbalance, microprice and spread at each trade |
| `bbo-1m` | one row a minute: the last best bid and ask, and the last trade | last trade only | once a minute | spread and top-of-book size at the bar close; no delta |
| `mbp-1` | every change of the best bid and ask, plus every trade | yes | continuous | time-weighted book imbalance between trades; quote dynamics |

Symbols were priced as the lead-month continuous contract (`MNQ.v.0`). The parent symbol (`MNQ.FUT`: every expiry
and calendar spread) costs 3% to 25% more for trade schemas and adds nothing we need.

## Cost by market, schema and period (USD, periods ending 2026-12-01)

**trades**

| Market | 3 months | 6 months | 1 year | 2 years | Per month (1-year rate) |
|---|---|---|---|---|---|
| MES | $35.17 | $68.01 | $136.25 | $260.99 | $11.35 |
| MNQ | $127.39 | $245.14 | $399.36 | $669.04 | $33.28 |
| M2K | $3.63 | $8.41 | $18.54 | $33.37 | $1.55 |
| MYM | $6.55 | $12.50 | $26.30 | $49.41 | $2.19 |
| MCL | $6.32 | $12.04 | $30.86 | $39.56 | $2.57 |
| All 5 | $179.07 | $346.11 | $611.31 | $1,052.36 | $50.94 |

**tbbo**

| Market | 3 months | 6 months | 1 year | 2 years | Per month (1-year rate) |
|---|---|---|---|---|---|
| MES | $58.61 | $113.35 | $227.08 | $434.98 | $18.92 |
| MNQ | $212.32 | $408.57 | $665.61 | $1,115.06 | $55.47 |
| M2K | $6.05 | $14.01 | $30.91 | $55.62 | $2.58 |
| MYM | $10.92 | $20.84 | $43.83 | $82.34 | $3.65 |
| MCL | $10.54 | $20.07 | $51.44 | $65.93 | $4.29 |
| All 5 | $298.45 | $576.84 | $1,018.86 | $1,753.93 | $84.90 |

**bbo-1m**

| Market | 3 months | 6 months | 1 year | 2 years | Per month (1-year rate) |
|---|---|---|---|---|---|
| Each of the 5 | $0.12 | $0.24 | $0.48 | $0.95 | $0.04 |
| All 5 | $0.60 | $1.21 | $2.39 | $4.76 | $0.20 |

**mbp-1**

| Market | 3 months | 6 months | 1 year | 2 years | Per month (1-year rate) |
|---|---|---|---|---|---|
| MES | $119.83 | $216.48 | $392.02 | $660.11 | $32.67 |
| MNQ | $305.67 | $583.47 | $997.16 | $1,574.02 | $83.10 |
| M2K | $33.68 | $62.96 | $112.55 | $176.36 | $9.38 |
| MYM | $43.67 | $74.89 | $154.51 | $274.86 | $12.88 |
| MCL | $17.40 | $29.22 | $59.75 | $85.31 | $4.98 |
| All 5 | $520.25 | $967.01 | $1,715.99 | $2,770.66 | $143.00 |

## How many months each budget buys

Months at the 1-year rate. "24+" means the budget covers the full 2 years priced above.

| Package | Per month | $25 | $50 | $100 | $200 |
|---|---|---|---|---|---|
| trades: M2K | $1.55 | 16 | 24+ | 24+ | 24+ |
| trades: MYM | $2.19 | 11 | 24+ | 24+ | 24+ |
| trades: MCL | $2.57 | 9.7 | 24+ | 24+ | 24+ |
| trades: MES | $11.35 | 2.2 | 4.4 | 8.8 | 18 |
| trades: MNQ | $33.28 | 0.8 | 1.5 | 3.0 | 6.0 |
| tbbo: M2K | $2.58 | 9.7 | 19 | 24+ | 24+ |
| tbbo: MYM | $3.65 | 6.8 | 14 | 24+ | 24+ |
| tbbo: MCL | $4.29 | 5.8 | 12 | 24+ | 24+ |
| tbbo: MES | $18.92 | 1.3 | 2.6 | 5.3 | 11 |
| tbbo: MNQ | $55.47 | 0.5 | 0.9 | 1.8 | 3.6 |
| trades: M2K + MYM + MCL | $6.31 | 4.0 | 7.9 | 16 | 24+ |
| tbbo: M2K + MYM + MCL | $10.51 | 2.4 | 4.8 | 9.5 | 19 |
| trades: all 5 | $50.94 | 0.5 | 1.0 | 2.0 | 3.9 |
| tbbo: all 5 | $84.90 | 0.3 | 0.6 | 1.2 | 2.4 |
| mbp-1: MCL | $4.98 | 5.0 | 10 | 24+ | 24+ |
| mbp-1: M2K | $9.38 | 2.7 | 5.3 | 11 | 24+ |
| mbp-1: all 5 | $143.00 | 0.2 | 0.3 | 0.7 | 1.4 |

`bbo-1m` for all 5 markets and 2 years is under $5 in total.

## The window a real order-flow round would use

The last 12 months of our bars (2025-12-02 to 2026-12-01) are the locked holdout. An order-flow round should
therefore buy the two years **before** it, 2023-12-01 to 2025-12-01: the first year for screening, the second for
validation. The matching holdout year is bought only if a finalist needs it.

| Market | trades, 2 years | tbbo, 2 years | tbbo, last year only | tbbo, holdout year (later, if needed) |
|---|---|---|---|---|
| M2K | $29.57 | $49.28 | $24.71 | $30.82 |
| MYM | $40.38 | $67.30 | $38.52 | $43.69 |
| MCL | $19.90 | $33.17 | $14.49 | $51.40 |
| MES | $205.21 | $342.02 | $207.90 | $226.32 |
| MNQ | $483.42 | $805.71 | $449.46 | $663.67 |
| **M2K + MYM + MCL** | **$89.85** | **$149.75** | **$77.72** | **$125.91** |

**Full-size contracts** (same window; not asked for, priced because price discovery happens there and the micros
follow them; a live NinjaTrader strategy can read the full-size contract's ticks while trading the micro, if the
TradeDay data subscription includes it, which is not verified):

| Market | trades, 2 years | tbbo, 2 years | tbbo, last year only |
|---|---|---|---|
| RTY (leads M2K) | $61.56 | $102.60 | $53.32 |
| YM (leads MYM) | $48.81 | $81.35 | $36.62 |
| CL (leads MCL) | $60.31 | $100.52 | $44.30 |
| NQ (leads MNQ) | $236.73 | $394.55 | $196.13 |
| ES (leads MES) | $276.22 | $460.36 | $256.23 |

NQ costs about half of MNQ: the micro prints far more (small) trades.

## Notes

- The estimator is free and exact for a given request, but Databento bills what is streamed: the same data
  downloaded twice is billed twice. The loader records every purchase before it does anything else and refuses a
  range that is already in the ledger.
- Credits left after the pilot: **$3.68** (expire about 2027-01-13). Any real order-flow purchase is new money and
  needs Connor's approval and a budget cap (`project_cap_usd` in `config/data_spend.yaml` is still not set).
- Estimates end on the dates shown. A different window must be re-estimated (free) before buying.
- Databento flagged two days of the pilot as degraded quality (2025-09-17 and 2025-09-24). A longer purchase will
  contain more such days; `metadata.get_dataset_condition` lists them for free.
