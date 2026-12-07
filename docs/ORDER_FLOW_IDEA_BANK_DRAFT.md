# Order-flow idea bank: DRAFT, NOT RUN (Round 3, Track B)

Written 2026-12-06 so Connor can decide whether to buy order-flow data. **Nothing here has been tested.** No trade
was simulated, no trial was spent and no result exists. If Connor orders an order-flow round, this draft becomes the
pre-registration (after his edits) and is committed again before the first backtest.

The only numbers below that come from data are **signal frequencies** from the pilot sample (3 months of M2K
`tbbo`, 61 regular sessions, `research/runs/2026-12-06-round3/orderflow_pilot.json`). They say how often a rule
would fire, not whether it makes money. The pilot is far too small for that and no price outcome was read.

## Rules that apply to every idea

- **Decisions at the close of a 1-minute bar or slower.** Features are sums over 1 to 15 minutes. No tick-speed
  scalping, no order-book queue games, no reaction to a single print (TradeDay forbids HFT and exploiting the
  simulated fill engine).
- **A feature only uses records known before the bar closes** (`research/orderflow.py`; look-ahead test in
  `tests/test_orderflow.py`).
- **Live feasibility is a condition of entry to the bank.** Every feature must be computable inside NinjaTrader
  from its own tick feed (`docs/ORDER_FLOW_NINJASCRIPT.md`). Features that need Databento-only fields are out.
- Gates, costs, the funnel and the holdout stay as they are. Every variant on every market is a trial against the
  lifetime budget (282 left after Round 3 Track A).
- Stops and targets stay in ADR units; flat before the close.

## Features available from the pipeline (per 1-minute bar)

| Feature | Meaning | Needs |
|---|---|---|
| `buy_vol`, `sell_vol`, `delta` | volume by aggressor side; delta = buy minus sell | trades |
| `delta_ratio` | delta / (buy + sell), from -1 to +1 | trades |
| `cum_delta`, `cum_delta_rth` | running delta since the session open / the regular-session open | trades |
| `count_imb` | (buy trades minus sell trades) / trades | trades |
| `large_buy_vol`, `large_sell_vol`, `large_delta` | volume in aggressor orders at or above the 99th percentile of order size over the previous 5 sessions (prints with one timestamp and side are one order) | trades |
| `book_imb_last`, `book_imb_mean` | (bid size minus ask size) / (bid size + ask size) at the best prices, just before each trade | tbbo |
| `micro_dev_last`, `micro_dev_mean` | microprice minus mid, in ticks; microprice = (bid size x ask + ask size x bid) / (bid size + ask size) | tbbo |
| `spread_ticks_*`, `bid_sz_last`, `ask_sz_last` | spread and top-of-book size at trade times | tbbo |

## The setups (draft)

Frequencies are from the M2K pilot: "per day" = signal bars per regular session capped at 3; "days" = share of
sessions with at least one signal.

| Setup | Rule (all on 1-minute closes, regular session) | Why an edge could exist | Honest prior | Pilot frequency | Variants | Data |
|---|---|---|---|---|---|---|
| `of_div` delta divergence | Price closes at a new session high while session cumulative delta is below its value at the previous new high: fade. Mirror at lows | A new high made on less net buying is being lifted by thin liquidity, not demand | Classic discretionary pattern, rarely tested honestly. Delta and price are highly correlated, so "divergence" is often noise | 1.6 per day, 79% of days | 2: any previous high; previous high at least 15 minutes earlier | trades |
| `of_absorb` absorption | 5-minute delta in the top 10% of the previous 5 sessions while price did not move with it: trade against the aggressor (with the passive side) | A large resting buyer or seller is absorbing the flow; when the aggressor gives up, price moves the other way | Plausible in the full-size contract; in a micro the "absorber" may just be the arbitrage link to the big contract | 0.4 per day, 28% of days | 3: 5 minutes top 10%; 15 minutes top 10%; 5 minutes top 5% | trades |
| `of_level_reject` imbalance at a key level | Price is within 0.03 ADR of the prior day's high (low) and 3-minute delta ratio is -0.30 or lower (+0.30 or higher): trade away from the level | Aggressive flow defending a level everyone watches | Level setups without flow failed in Round 1; flow may or may not add information | 0.9 per day, 36% of days | 2: prior-day levels; overnight levels | trades |
| `of_level_break` | Same levels; price closes beyond the level with 3-minute delta ratio of 0.30 or more in the break direction: follow | A break backed by aggressive flow is less likely to be a stop run | Same as above | not counted in the pilot | 2: prior-day; overnight | trades |
| `of_break` aggressive-flow breakout | First close beyond the range of the previous 30 minutes, with 5-minute delta ratio of 0.20 or more in that direction and net large-trade delta in that direction: follow | Breakouts with one-sided aggressive flow and large orders behind them continue more often | Round 1 and 2 breakouts had no edge on bars; this asks whether flow separates the good ones. **If Connor reads this as a tweak of closed breakout setups, drop it** | 3.0 per day (fires on every session; needs a tighter threshold) | 2: with and without the large-trade condition | trades |
| `of_large` large-trade follow | Net large-trade delta over 15 minutes is in the top 10% of the previous 5 sessions: follow it | Large aggressive orders carry information | In M2K a "large" order is 10 to 13 contracts (the pilot's threshold): retail size, not institutions. More meaningful on the full-size contract | not counted in the pilot | 2: 15 minutes; 30 minutes | trades |
| `of_book` book pressure | Mean top-of-book imbalance over 5 minutes is 0.15 or more and the microprice leans the same way: follow. Mirror | Persistent size on one side shows resting interest | Weak at this horizon: top-of-book imbalance predicts the next few seconds, not the next 5 minutes; and the quote is only sampled at trade times. Kept because Connor asked for imbalance and microprice | 1.8 per day, 77% of days | 2: threshold 0.15; 0.25 | tbbo |

Context filters that order flow adds (for Stage B, charged to the setup they filter): session cumulative delta
agrees / disagrees with the trade; spread wider than usual (skip).

**Leader variant (optional, doubles Stage A):** compute the same flow features on the full-size contract (RTY for
M2K, YM for MYM, CL for MCL) and trade the micro. Price discovery happens in the full-size contract. It needs that
contract's ticks in research and in NinjaTrader live (data subscription not verified).

## Trial cost

| Item | Trials |
|---|---|
| Stage A: 15 variants x 3 markets (M2K, MYM, MCL) | 45 |
| Two full survivor runs (filters 11 + exits 16 + sizing 12 + removal tests 6 = 45 each) | 90 |
| **Micro-only round** | **135** |
| Leader variant: 15 variants x 3 markets more | 45 |
| One more survivor run | 45 |
| **With the leader variant** | **225** |
| Lifetime trials left before this round | 282 |

Both versions fit, but the larger one leaves 57 trials for everything after it. Adding MES or MNQ adds 15 trials
per market and most of the data cost.

## Data and budget for a real round

The round needs two years before the holdout (2023-12-01 to 2025-12-01): one for screening, one for validation.
With one year only, a setup that trades once a day has about 125 validation trades, under the 200-trade gate.

| Option | What | Cost (estimate) |
|---|---|---|
| A | `trades` for M2K, MYM, MCL, 2 years | $90 |
| B | `tbbo` for M2K, MYM, MCL, 2 years (adds book features and real spreads) | $150 |
| C | B plus `trades` for RTY, YM, CL (the leader variant) | $320 |
| D | B plus MES `tbbo` | $492 |
| E | everything for all 5 micros, `tbbo` | about $1,300 |
| later | the holdout year for a finalist's markets, `tbbo`, M2K + MYM + MCL | $126 |

Credits left: $3.68. Every option is new money and Connor's decision. See `docs/ORDER_FLOW_COSTS.md`.

## What the pilot did and did not show

- **Did:** the pipeline runs on real `tbbo` data end to end; tick volume matches our 1-minute bars on 98.5% of bars
  (one roll day differs); the aggressor side is present on 99.998% of trades; a price-versus-quote rule reproduces
  the exchange's side on 99.995% of trades (good news for computing delta in NinjaTrader); features are causal.
- **Did, for costs:** M2K's best bid and ask hold a median of 3 contracts at trade times and the spread averages
  1.2 ticks. A market order for 10 or more M2K contracts will often take more than the best price. Our cost model
  (1 tick of slippage per side at any size) is optimistic for multi-contract M2K orders. Not a strategy result;
  a cost-model question for Connor.
- **Did not:** say anything about whether any setup above makes money. No outcome was measured.
