# Research report, Round 3 (2026-12-06, unattended run)

Ordered by Connor on 2026-12-06: Track A (a book of low-frequency strategies on existing data), Track B (order
flow: prices, one small pilot, pipeline, a draft idea bank) and a read-only tools scout. Every number comes from
`research/runs/2026-12-06-round3/*.json`, `data/orderflow_costs.json` or `data/spend_ledger.json`.

## 1. Summary

**No book passed, because no book could be built.** No component met the component gates, and a book is never
built from rejects.

- **Track A:** 138 pre-registered tests of selective setups. **One** showed lift of 2 standard errors over random
  direction on screening data (about 3 would be expected from chance alone). It advanced (MES noise-area breakout
  with the wide band) and then **failed validation**: its lift over random fell to 0.6 standard errors, it lost
  money in the last 12 months, and it lost money under every stress test. 148 trials used. Holdout not opened.
- **Track B:** the pilot proved the pipeline; it says nothing about profit, by design.
  - **Prices:** MNQ tick data costs about $33 a month (`trades`) or $55 a month (`tbbo`). M2K, MYM and MCL cost $1.50
    to $4.30 a month each.
  - **Pilot bought:** 3 months of **M2K** `tbbo` (2.58 million trades, 66 trading days) for **$5.39**. Not MNQ:
    $8 buys about one week of MNQ.
  - **Pipeline:** built, tested (including a look-ahead test) and run on the pilot. Tick volume matches our
    1-minute bars on 98.5% of bars.
  - **Signal frequency:** the five draft order-flow signals fire between 0.4 and 3 times a day on M2K.
  - **A cost finding:** M2K's best bid and ask hold a median of 3 contracts. Our 1-tick slippage assumption is
    optimistic for M2K orders of 10 contracts or more.
- **Tools scout:** none of the tools is worth using now. One (hftbacktest) is worth using later, once a strategy
  exists whose fills need checking.
- **Lifetime trials:** 718 of 1,000 used, 282 left. **Databento credits:** $3.68 left.
- **Three rounds, 510 setup-market tests on 1-minute bars, no strategy that passes.** My recommendation is in
  section 6: do not buy order-flow data on this evidence unless you want one last, capped attempt; if you do, it is
  about $150, not for MNQ, and a near-free NinjaTrader parity check should come first.

## 2. Track A: the low-frequency book

### What was tested

Pre-registered in `research/IDEA_BANK_ROUND3.md` and committed before any result (commit `8216f2e`).

| Group | Setups | Tests (setup x variant x market) |
|---|---|---|
| (a) Round 1 setups dropped by the activity pre-check, never run | 12 | 59 |
| (a) Round 1 variants dropped "by construction" (large gaps, far-from-open fades) | 2 | 20 |
| (a) Round 2 setups dropped by the activity pre-check, never run | 6 | 24 |
| (a) EIA crude report momentum on MCL (Round 2 dropped the idea for activity) | 1 | 2 |
| (b) New: daily streak reversal, daily volume-conditioned reversal (Vibe-Trading alpha101 #12), prior-week breakout, multi-day channel breakout | 4 | 33 |
| **Total** | **24 setup names** | **138** |

Nothing that was ever tested in Round 1 or 2 was re-run (a test checks this against the old result files). The
candidates traded between 0.01 and 0.85 times a day; the median was 0.36 (about 2 trades a week).

### Trials

| Stage | Allowed | Used |
|---|---|---|
| A: every candidate once | 138 | 138 |
| C: 10 exits per survivor | 60 | 10 |
| K: the book's sizing grid | 12 | 0 (no book) |
| **Track A** | **250 allowed, 210 allocated** | **148** |

### Stage A (screening data): 1 of 138 advanced

Lift = the setup's average trade before costs minus the average of the same entries with random direction, in
standard errors (z). The bar is 2.

| Result | Count |
|---|---|
| Tests | 138 |
| Too few trades to judge (under 80) | 14 |
| Lift of 2 or more | 1 |
| Lift of -2 or less | 1 |
| Average lift across all tests | 0.15 |
| Profit before costs | 61 |
| Profit after costs | 54 |
| Advanced | 1 |

This is what no edge looks like: about half the tests positive, one above the bar, one equally far below it.

Best result per setup (the full table is in `stage_A.json`):

| Setup | Tests | Trades a day | Best lift (market) | Worst lift | Tests profitable after costs |
|---|---|---|---|---|---|
| `noise_break` mult=1.5 | 5 | 0.71 to 0.76 | **2.07 (MES)** | 0.60 | 4 |
| `pwh_break` (new) | 5 | 0.20 to 0.26 | 1.77 (MCL) | 0.17 | 4 |
| `d_a12` (new) | 10 | 0.31 to 0.56 | 1.61 (M2K) | -0.70 | 4 |
| `nr_break` | 6 | 0.33 to 0.69 | 1.50 (MES) | -0.92 | 3 |
| `pdh_break` | 5 | 0.39 to 0.54 | 1.44 (M2K) | -0.37 | 2 |
| `nday_break` (new) | 10 | 0.13 to 0.28 | 1.40 (MNQ) | 0.09 | 5 |
| `gap_go` | 9 | 0.18 to 0.53 | 1.38 (MES) | 0.04 | 7 |
| `x_div_fade` | 7 | 0.01 to 0.58 | 1.31 (MNQ) | -0.55 | 3 |
| `extreme_fade` | 10 | 0.18 to 0.41 | 1.15 (M2K) | -2.11 | 2 |
| `eia_mom` | 2 | 0.13 to 0.14 | 1.14 (MCL) | -0.38 | 1 |
| `xs_voladj` | 2 | 0.49 to 0.73 | 1.01 (MES) | 0.24 | 1 |
| `burst_go` | 10 | 0.09 to 0.32 | 0.95 (MES) | -0.53 | 3 |
| `orb_vol` | 3 | 0.39 to 0.53 | 0.86 (M2K) | 0.13 | 3 |
| `open_drive` | 8 | 0.32 to 0.56 | 0.84 (MCL) | -1.61 | 4 |
| `streak_rev` (new) | 8 | 0.09 to 0.26 | 0.77 (MNQ) | -0.39 | 3 |
| `x_leader` | 8 | 0.19 to 0.85 | 0.66 (MYM) | -0.71 | 1 |
| `vwap_pullback` | 7 | 0.58 to 0.60 | 0.62 (M2K) | -1.31 | 2 |
| `clv_pressure` | 5 | 0.28 to 0.56 | 0.39 (MES) | -0.31 | 2 |
| `wick_reject` | 4 | 0.53 to 0.73 | 0.25 (MCL) | -0.35 | 0 |
| `xs_mom` | 1 | 0.74 | 0.23 (MES) | 0.23 | 0 |
| `gap_fade` | 9 | 0.18 to 0.53 | 0.07 (MCL) | -1.27 | 0 |
| `xs_rev` | 1 | 0.75 | -0.08 (MES) | -0.08 | 0 |
| `climax_fade` | 2 | 0.42 to 0.76 | -0.17 (MNQ) | -0.83 | 0 |
| `vwap_rev` | 1 | 0.66 | -0.93 (M2K) | -0.93 | 0 |

Why the others died (a test can fail several rules): lift below 2 (137); no neighbour with lift (114); lift not
positive in both halves (99); no profit before costs (77); fewer than 80 trades (14).

**Near-misses, not winners:** `pwh_break` on MCL (1.77), `d_a12` on M2K (1.61), `nr_break` on MES (1.50) and
`noise_break` on MNQ (1.44). They were not advanced and not re-tuned. The noise-area breakout family now has the
best lift in two rounds on MNQ and MES; it also failed validation in both.

### The one component that advanced: MES `noise_break` mult=1.5

Stage C chose the bracket exit (stop 0.25 ADR, target equal to the stop) on a plateau; 7 of the 10 exits were
profitable on screening data. Validation data (498 days, walk-forward in 4 folds):

| Component gate | Needed | Result | Met? |
|---|---|---|---|
| Out-of-sample trades | 100 or more | 330 (0.66 a day) | yes |
| Beats random direction on validation data | lift of 2 or more | 0.62 | **no** |
| Profit after costs out of sample | above 0 | +$392 at 1 contract; +$496 at $300 risk | yes (barely: $1.19 a trade) |
| Recency (last 252 days) | above 0 | -$1,238 | **no** |
| Stress tests | all profitable | 2x slippage -$599; +$1 commission -$304; entries 1 bar late -$486; best 5% of days removed -$1,965 | **no** |
| Look-ahead check | identical trades | identical | yes |
| Deflated Sharpe (718 lifetime trials) | 0.95 or more | 0.00 | **no** |
| PBO over the 10 exits | 0.50 or less | 0.05 | yes |

Four of eight gates failed. Fold results: -$313, +$853, +$924, -$1,072. Same rules on related markets (validation
days): MNQ +$5,490, MYM -$1,829, M2K -$814. For information only: alone on a FastPass account at $300 risk it
passes 4% of simulated evaluations in 39 days (26% blow, 70% run out of time).

**It is rejected.** The edge seen on screening data did not hold out of sample.

### The book

**No book is possible.** Zero components survived, so Stage K built nothing and spent no trials. The book
simulator exists and is tested (shared drawdown, combined position limit, overlapping trades merged with their
worst excursions added, 45% consistency, intraday dip = fail), and it was exercised end to end on synthetic data
with a planted edge. There are no book numbers to report: no activity, pass rate, days to pass, blow rate, funded
results or EV, because there is no book.

## 3. Track B: order flow

### Cost table

Full tables: `docs/ORDER_FLOW_COSTS.md`. All figures are Databento's free estimates; nothing was bought for them.

| Per month (USD) | MES | MNQ | M2K | MYM | MCL | All 5 |
|---|---|---|---|---|---|---|
| `trades` | 11.35 | 33.28 | 1.55 | 2.19 | 2.57 | 50.94 |
| `tbbo` | 18.92 | 55.47 | 2.58 | 3.65 | 4.29 | 84.90 |
| `bbo-1m` | 0.04 | 0.04 | 0.04 | 0.04 | 0.04 | 0.20 |
| `mbp-1` | 32.67 | 83.10 | 9.38 | 12.88 | 4.98 | 143.00 |

| Two years ending 2026-12-01 (USD) | MES | MNQ | M2K | MYM | MCL | All 5 |
|---|---|---|---|---|---|---|
| `trades` | 260.99 | 669.04 | 33.37 | 49.41 | 39.56 | 1,052.36 |
| `tbbo` | 434.98 | 1,115.06 | 55.62 | 82.34 | 65.93 | 1,753.93 |
| `mbp-1` | 660.11 | 1,574.02 | 176.36 | 274.86 | 85.31 | 2,770.66 |

What a budget buys, in months: $25 buys 16 months of M2K `trades` or under 1 month of MNQ `trades`; $100 buys 9.5
months of `tbbo` for M2K + MYM + MCL together, or 1.8 months of MNQ `tbbo`; $200 buys 2.4 months of `tbbo` for
all five. The 3-, 6- and 12-month columns and the $25 / $50 / $100 / $200 table are in the cost document.

### Pilot

| | |
|---|---|
| Bought | M2K lead-month contract, `tbbo`, 2025-08-01 to 2025-10-31 |
| Cost | $5.39 (cap $8). Logged in `docs/DATA_SPEND.md` |
| Size | 2,582,449 trades, 66 trading days |
| Why M2K, not MNQ | One month of MNQ `tbbo` is $40.94 and one week is $7.78. M2K gave 13 times more days for less money |
| Why this window | The latest three full months before the holdout (which starts 2025-12-02) |
| Data quality | 2 days flagged "degraded" by Databento (2025-09-17, 2025-09-24); 0.07% of quotes crossed or too wide and left out |

### Pipeline status: built, tested, run

- `research/orderflow.py`: per-minute buy volume, sell volume, delta, delta ratio, cumulative delta (session and
  regular session), trade-count imbalance, large-trade volume and delta, top-of-book imbalance, microprice
  deviation, spread and top-of-book size; joined to the stored 1-minute bars.
- `tests/test_orderflow.py` (7 tests): the arithmetic on hand-made ticks; cumulative delta resets; a print received
  after the minute boundary counts in the next bar; large-trade thresholds use earlier days only; **look-ahead
  test** (cut the tick stream at three points: every closed bar is unchanged); draft signals are causal; the $8 cap.
- On the pilot: tick volume equals bar volume on 98.5% of bars and is within 10% on 65 of 66 days (the exception is
  the September roll day, where the two series roll one day apart). The aggressor side is present on 99.998% of
  trades. 53 of 2.58 million prints arrived after their minute boundary.

### What the pilot data looks like (M2K, regular session)

| | |
|---|---|
| Volume per minute | 123 contracts in 75 trades |
| Median trade | 1 contract; 99th percentile aggressor order 10 contracts |
| "Large trade" threshold (99th percentile, previous 5 sessions) | 10 to 13 contracts |
| Minutes with a large trade | 36% |
| Typical one-minute delta | 28 contracts (absolute); median delta ratio 0.22 |
| Spread | 1.2 ticks on average |
| Size at the best bid or ask (at trade times) | **median 3 contracts** |
| Price-versus-quote rule reproduces the exchange's aggressor side | 99.995% of trades |

### Signal-frequency estimates (frequency only; no outcome was read)

61 regular sessions (the first 5 are warm-up for the large-trade threshold).

| Draft signal | Trades a day if capped at 3 | Days with at least one signal |
|---|---|---|
| Delta divergence at a new session high or low | 1.6 | 79% |
| Absorption (one-sided 5-minute delta, price did not follow) | 0.4 | 28% |
| Imbalance at the prior day's high or low | 0.9 | 36% |
| Aggressive-flow breakout of the last 30 minutes' range | 3.0 | 100% (too loose as drafted) |
| Book pressure (top-of-book imbalance and microprice) | 1.8 | 77% |

Reading: three of the five would meet the 1-trade-a-day activity gate alone on M2K; absorption and the level setup
would need to be part of a book. **Nothing here says whether any of them makes money.**

### Draft order-flow idea bank (NOT run)

`docs/ORDER_FLOW_IDEA_BANK_DRAFT.md`. Seven setups, all decided on 1-minute closes or slower: delta divergence,
absorption, level rejection, level break, aggressive-flow breakout, large-trade follow, book pressure. Each has a
rationale and an honest prior.

| | Trials |
|---|---|
| Stage A: 15 variants x 3 markets (M2K, MYM, MCL) | 45 |
| Two full survivor runs | 90 |
| **Micro-only round** | **135** |
| With the "leader" variant (flow measured on RTY, YM, CL) | 225 |
| Lifetime trials left | 282 |

### NinjaScript feasibility

`docs/ORDER_FLOW_NINJASCRIPT.md`. Not built, not run; from NinjaTrader's documentation.

- **Feasible from NinjaTrader's own feed:** buy and sell volume, delta and cumulative delta, by classifying each
  trade against the bid and ask in `OnMarketData`. No bridge to Python is needed.
- **Feasible with differences to check:** trade counts and large-trade grouping (the feed may bundle fills
  differently from the exchange prints).
- **Live only:** top-of-book size, so book imbalance and microprice cannot be backfilled or backtested in
  NinjaTrader.
- **Risks:** a strategy started mid-session has the wrong cumulative delta unless Tick Replay rebuilds it; Tick
  Replay is not meant for strategy backtests; Tradovate and Rithmic feeds differ.
- **Required before any live use:** a parity check: record one session of ticks in NinjaTrader, buy the same day
  from Databento (cents), compare per minute.
- Not verified: whether a TradeDay login includes NinjaTrader's Order Flow+ and the full-size contracts' ticks.

### Budget for a real order-flow round

The round needs the two years before the holdout (2023-12-01 to 2025-12-01).

| Option | What | Data cost | Trials |
|---|---|---|---|
| A | `trades`: M2K, MYM, MCL | $90 | 135 |
| B | `tbbo`: M2K, MYM, MCL | $150 | 135 |
| C | B plus `trades` for RTY, YM, CL (leader variant) | $320 | 225 |
| D | B plus MES `tbbo` | $492 | 150 |
| E | `tbbo` for all five micros | about $1,300 | 165 |
| later | holdout year for a finalist (M2K, MYM, MCL `tbbo`) | $126 | 0 |

## 4. Tools scout verdicts

Full reasoning: `docs/TOOLS_SCOUT.md` (drafted from public pages; nothing was installed or run).

| Tool | Verdict | Why |
|---|---|---|
| gplearn (genetic programming) | **Do not use** | A default run scores 20,000 formulas: 20 times the whole lifetime budget. It fits correlation with the next bar, not a backtest with stops, costs and prop rules |
| finclaw (now StratEvo) | **Do not use** | Stocks and crypto, multi-day holds, a 4-commit repo, and the evolution engine appears to be a paid tier (third-party bot rule) |
| Microsoft RD-Agent | **Do not use** | Cannot run without LLM API calls inside the research loop, which Connor's rules forbid; Linux and Docker only |
| QuantEvolve | **Reference only** | A paper with no public code; daily bars with overnight holds. One free idea: map idea types to force variety in the next idea bank |
| pysystemtrade | **Reference only** | Built for daily data, multi-week holds and Interactive Brokers. Worth reading for cost discipline and signal combination; GPL, so no code copied |
| hftbacktest | **Use later** | Useful only once a strategy passes on bars and either uses limit orders or fails at 2 ticks of slippage. Needs order-book tick data |

## 5. Trials and credits

| | |
|---|---|
| Lifetime trials before Round 3 | 570 |
| Used in Round 3 (Track A) | 148 |
| **Lifetime trials used** | **718 of 1,000** |
| **Left** | **282** |
| Databento credits before Round 3 | $9.07 |
| Spent in Round 3 (pilot) | $5.39 |
| **Credits left** | **$3.68** (expire about 2027-01-13) |
| Total data spend to date | $58.31 |
| Evaluation fees spent | $0 |
| Holdout | never opened |
| Python tests | 221 pass |

## 6. Decisions made without you, and the recommended next step

### Decisions made without you

All 31 are in `docs/DECISIONS_NEEDED.md` under "Made during unattended run (Round 3)" (items 57 to 87). The ones
most worth your attention:

1. **The pilot is M2K, not MNQ** (item 76). MNQ was your example; it does not fit $8.
2. **Components were judged with 80 screening trades and 100 out-of-sample trades as the minimum** (item 61), down
   from 150 and 200, because a once-a-week setup cannot reach those. The 200-trade gate was kept for the book.
3. **"Beats random" on validation data was set at 2 standard errors** (item 62), the stricter reading.
4. **`noise_break` mult=1.5 was included** (item 59) because it was never run, although it is the sibling of the
   Round 2 near-miss. It turned out to be the one candidate that advanced, and it failed.
5. **Overlapping trades in a book are merged with their worst excursions added** (item 65). Conservative; untested
   on real data because no book was built.
6. **The turn-of-the-month idea was dropped** (item 69): the random-direction baseline cannot test a long-only rule.
7. **Sub-agents did the read-only research** for the tools scout and the order-flow references (item 86).

Two things I found that are yours to decide, not mine:

- **The Deflated Sharpe bar.** As implemented since Round 1, it asks for a daily Sharpe of 0.25 (about 4 a year),
  because the spread of trial Sharpes is inflated by trials that lose heavily to costs. With the textbook spread
  the bar is about 2.3 a year. I did not change the gate. It did not decide anything this round (the component
  fails either way: 0.00 and 0.002), but it would decide the fate of a real but modest edge.
- **The cost model for M2K.** A median of 3 contracts at the best price means larger M2K orders will pay more than
  1 tick. Only M2K has been checked.

### Recommended next step

A recommendation, not a decision.

**Is order-flow data worth buying?** On the evidence so far, I would not buy it yet, and I would not buy MNQ or
MES at all.

- Three rounds and 510 setup-market tests on 1-minute bars have produced results that look like noise. This round,
  1 test in 137 cleared the bar where chance predicts about 3. More bar-based ideas are unlikely to change that,
  and 282 trials are left.
- Order flow is the only genuinely new information on the table, which is the case for one more attempt. The case
  against: the micros follow the full-size contracts, so their own flow may carry little; the thin M2K book raises
  real costs; and my own estimate (a judgement, not a measurement) is that the chance of finding a strategy that
  passes every current gate is low, under 1 in 10.
- If you do want that attempt, the sensible size is **Option B: `tbbo` for M2K, MYM and MCL, two years, about
  $150** and 135 trials. MNQ alone would cost $806 for the same window. Set `project_cap_usd` first.

**In order, what I would do:**

1. **Decide stop or one last attempt.** Stopping costs nothing more: total spend is $58.31 and no evaluation has
   been bought. Buying an evaluation with any strategy found so far is not supported by the simulations (the best,
   Round 2's MNQ breakout, passes 28% of the time against a 60% gate).
2. **If continuing, run the NinjaTrader parity check before buying anything.** It costs cents (one day of M2K
   `tbbo`, inside the $3.68 of credits) plus one session of you recording ticks in NinjaTrader's sim. If
   NinjaTrader cannot reproduce delta closely, an order-flow round is pointless whatever the research finds.
3. **If parity holds, buy Option B and run the draft idea bank once**, pre-registered after your edits, with a
   written stop rule: if Stage A again shows no more lift than chance, the project ends.
4. **Settle the two open method questions first** (the Deflated Sharpe spread; the M2K cost model), because
   changing either after a result would be moving the goalposts.
5. Housekeeping still open from Round 1: rotate the old Tradovate secret, fix line 1 of `.env`, compare the spend
   ledger with the Databento portal, back the repo up.
