# RESEARCH REPORT: overnight run 2026-12-02

Gate profile: **TradeDay FastPass 50K End of Day** (the only one for this run). Data source: databento. The holdout (last 20% of each instrument's days) was not opened.

## 1. Bottom line

**No strategy has been tested on real data, so there are no winners and no near-misses to report.** The run stopped before Phase 3. Four items in the overnight instruction were blank or are Connor's alone to set, and each one gates the 1-minute data purchase or the research itself:

| Needed from Connor | What the instruction said | Why Claude did not fill it in |
|---|---|---|
| Data budget for tonight | "up to $[__] total" | Spending his credits needs his number. The standing rule is to ask before any download over $5 |
| Years of 1-minute history | "[__] years" | Sets the cost and how many out-of-sample trades are possible |
| Screening / validation split | "[first part]" and "[middle]" | Only the 20% holdout was stated |
| The real-data research lock | not mentioned | `real_data_research_confirmed` in `config/research.yaml` is false, and the logged decision is that only Connor sets it |

What did get done: Phase 1 (feasibility screen on real daily bars, $0.60), Phase 2 (pre-registered idea bank and trial budget), the FastPass 50K profile from TradeDay's official pages, and the whole Phase 3 funnel, built and proven end to end on synthetic data. Once the four items are set, the run starts with the commands in section 7.

**Update, 2026-12-02:** Connor cancelled the run ("no more research, halt now"). Nothing further was bought or run. Section 7 describes what a restart would need.

## 2. Feasibility and data spend

**4 of 40 products pass:** MES, M2K, MYM, MCL. Full tables: `docs/FEASIBILITY.md`.

| | USD |
|---|---|
| Databento credits at the start of the project | 61.99 |
| Spent on ohlcv-1d data (40 downloads) | 0.60 |
| Spent on ohlcv-1m data (1 downloads) | 0.12 |
| **Total spent** | **0.71** |
| **Credits remaining** | **61.28** |

Every purchase is listed in `docs/DATA_SPEND.md`.

## 3. Everything tried

- **Ideas in the bank:** 19 entry setups (34 variants), 17 filter states in 8 families, 16 exits in 4 templates, plus daily risk settings. Pre-registered in `research/IDEA_BANK.md`.
- **Trials used:** 0 of a budget of 1,000. Every one counts toward the Deflated Sharpe.

## 4. Results by stage

This shows where any edge comes from: the setup (A), the filters (B) or the exits and risk rules (C).

No stage has run.

## 5. Finalists that met every gate

Validation has not run.

## 6. Near-misses (NOT winners)

Validation has not run.

## 7. What Connor needs to set, with Claude's recommendation

These are recommendations. Nothing below is decided.

### 7.1 History length and data budget

Free Databento estimates for 1-minute data ending 2026-12-01, for the four products that passed the feasibility screen:

| Product | 1 year | 2 years | 3 years | 4 years | 5 years |
|---|---|---|---|---|---|
| M2K | $1.53 | $3.01 | $4.46 | $5.88 | $7.42 |
| MYM | $1.60 | $3.16 | $4.67 | $6.22 | $7.81 |
| MES | $2.06 | $4.07 | $6.00 | $7.95 | $9.89 |
| MCL | $4.45 | $7.33 | $10.31 | $13.28 | $16.58 |
| **All four** | **$9.64** | **$17.57** | **$25.44** | **$33.33** | **$41.70** |

Credits remaining now: $61.28.

**Recommendation: 5 years of all four, budget $42.** It leaves about $19.50 of credits. The reason is the 200 out-of-sample trade gate. Most setups trade at most once a day, so validation needs well over 200 days:

| History | Total days | Screening (45%) | Validation (35%) | Holdout (20%) | Can a once-a-day setup reach 200 validation trades? |
|---|---|---|---|---|---|
| 3 years | about 756 | 340 | 265 | 151 | Only if it trades on more than 75% of days |
| 5 years | about 1,260 | 567 | 441 | 252 | Yes, if it trades on about half of days |

A cheaper option is 5 years without MCL ($25.12). MCL is the most expensive product and has no related market in the run for the cross-market stress test.

### 7.2 Screening / validation split

**Recommendation: 45% screening, 35% validation, 20% holdout.** A larger screening share finds more, and a larger validation share proves more. With the 200-trade gate on validation data, validation should not be the short part.

### 7.3 The real-data lock

Set `real_data_research_confirmed: true` in `config/research.yaml` yourself. By the logged decision, that line confirms three things: the search budget (1,000 trials, in `research/IDEA_BANK.md`), the gates (`config/thresholds.yaml`, unchanged) and the cost assumptions (`config/costs.yaml`: $1.50 per micro round turn, 1 tick of slippage per side).

### 7.4 Starting the run

1. Put the split in `config/overnight.yaml` (`split.screen`, `split.validate`).
2. Set the lock in `config/research.yaml`.
3. Tell Claude the years and the budget. Claude then buys the data cheapest first through the spend guard and runs:

```
uv run python -m research.funnel --stage all
uv run python -m research.overnight_report --out docs/RESEARCH_REPORT_2026-12-02.md
```

Each stage writes a result file and is skipped on a restart, so the run resumes where it stopped. On synthetic data the whole funnel took about 2 minutes for 2 instruments and 500 days; expect roughly 20 to 40 minutes for 4 instruments and 5 years.

### 7.5 Smaller settings Claude chose that Connor should confirm

| Setting | Value used | Why |
|---|---|---|
| Evaluation horizon in the simulator | 120 trading days | FastPass has no time limit and a one-time fee, so the old 60-day placeholder would count slow passes as failures |
| Funded horizon in the simulator | 120 trading days | Payouts are counted only inside this window, which understates a strategy that survives longer |
| Feasibility pass rules | See `docs/FEASIBILITY.md` | Fixed before the download. MNQ and MGC fail on size at 1 contract |
| Full-size commission in the feasibility screen | $5.00 per round turn | TradeDay publishes no commission schedule. It did not change any result: every full-size contract failed on size |

## 8. What the first two phases already show

1. **Only four markets fit a $2,000 drawdown at one contract:** MES, M2K, MYM and MCL. A one-contract loss of one average daily range is above $500 on 88% of recent days for MNQ and 82% for MGC. Connor can override the screen for MNQ; with a stop of a quarter of the daily range, one MNQ stop-out is roughly $185.
2. **The payout rule sets a minimum size.** A funded payout needs 5 days of at least $150 profit. One MES contract with a stop and target of a quarter of the daily range wins roughly $80 per trade, so a one-contract account would almost never qualify. Size is therefore part of every strategy in Stage C (1 to 12 micros; the funded limit is 20).
3. **Payouts are capped.** $1,500 per cycle at an 80% split is $1,200 to the trader per cycle. That is the ceiling on expected value, whatever the strategy.
4. **A fair coin cannot meet the pass-rate gate.** Against a fixed $2,000 drawdown and a $3,000 target, a zero-edge, zero-cost bet passes at most 40% of the time (2,000 / 5,000). The trailing drawdown, costs and the consistency rule push that lower. On no-edge synthetic data the matched zero-edge baseline passed about 20% of the time.
5. **The funnel does not invent edges.** On no-edge synthetic data, 0 of 68 setups advanced past Stage A. On synthetic data with a planted edge, 8 advanced and 6 reached validation; all 6 were still refused as winners because the test had fewer than 200 out-of-sample trades.

## 9. Recommended next hypotheses

There are no results to build on yet, so these come from the rules and the feasibility screen:

1. Setups that trade on most days should be favoured, because both the 200-trade gate and the 5 profitable days rule reward frequency. The opening range, overnight range and time-of-day setups fire nearly every day.
2. The three index micros (MES, MYM, M2K) are closely related. A setup that works on one and fails on the other two should be treated as one market's quirk. The stress stage already tests this.
3. If nothing passes on the four markets, the next candidates are MNQ at one contract with tight stops (needs Connor's override of the screen) and the FastPass 100K or 150K plans, where a larger drawdown admits more markets. Both are Connor's decisions.

## 10. Is opening the holdout justified?

**No.** There is no finalist. The holdout has not been loaded: `research/funnel.py` drops it before any bar object is built, and a test checks that. Opening it is Connor's decision and should wait for a finalist that meets every gate on validation data.

## 11. Limits and things to know

1. **The Deflated Sharpe gate is strict as applied.** It deflates out-of-sample returns by the full trial count (up to 1,000), as instructed. On the planted-edge synthetic run, a strategy with an annualised out-of-sample Sharpe above 10 still scored 0.00, because the many real edges in that data inflated the spread of trial Sharpes. On real data the hurdle will be lower, but it is still the gate most likely to reject a real edge. The gate is unchanged; this is a flag for Connor.
2. **TradeDay liquidates positions 2 minutes before tier-1 news and allows re-entry 2 minutes after.** The backtest does not model this. Setups that hold through 09:00 CT or 13:00 CT releases are affected.
3. **TradeDay's official pages disagree with each other** on the minimum trading days (3, none, or 7), the funded drawdown ($2,000 on the plan card, $1,500 in one worked example) and whether the fee is one-time. The stricter value is used, and three rules are simulated under both readings.
4. **Commissions are not published by TradeDay.** The $1.50 per micro round turn is still a placeholder. The stress test adds $1.
5. **Not found on official pages:** payout frequency, what happens to the drawdown after a payout (modelled the strict way: the floor does not move down), and any daily loss limit.
6. **The funded position limit is 2 contracts or 20 micros**, lower than the evaluation's 50 micros. The simulator applies each stage's limit. The scaling rule (+1 contract per $2,000 of profit) is not modelled.
7. **Partial exits were not tested** (they need 2 or more contracts per trade and an engine change).
8. **Feasibility used 24-hour UTC days**, which slightly overstates a session's range. QG (E-mini natural gas) was not screened: its download hung twice. It trades far less than QM, which failed on liquidity.
9. **LuxAlgo cross-check and the Kronos filter were not run.** Both apply only to finalists. Node 24 is installed, so `npx` is available when there is a finalist.
10. **One possible unrecorded charge:** the QG request that hung may have been billed (about $0.015) without reaching the ledger. Compare `docs/DATA_SPEND.md` with the Databento portal.

