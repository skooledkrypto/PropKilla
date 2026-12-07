# Research report, Round 4 (2026-12-07): the last free ideas

Connor's instruction: "Exhaust all free strategy options before giving up."

## 1. Summary

**Nothing passed. No component survived, so no book was built.** The holdout was not opened. Nothing was spent.

- 70 pre-registered tests of ideas that Rounds 1 to 3 could not test (`research/IDEA_BANK_ROUND4.md`, committed
  before any result in `37acf71`).
- 1 of the 70 showed lift of 2 standard errors over its baseline on screening data. Chance alone predicts 1 or 2.
- That one (MYM, trade in the direction of the Sunday-reopen gap) failed 6 of 8 component gates on validation
  data: its lift fell from 2.09 to 0.06 standard errors and it lost $239 out of sample at one contract.
- 80 trials used. Lifetime: 798 of 1,000 used, 202 left.
- Across all four rounds: 580 setup-market tests, 7 with lift of 2 standard errors. Chance alone predicts about
  13. None held up on validation data.

In Claude's judgement the free strategy options on this data are now exhausted. Section 5 lists what is left; none
of it is a new free strategy idea.

## 2. What was tested

Same data (5 years of 1-minute bars; MES, M2K, MYM, MCL, MNQ), same account (TradeDay FastPass 50K End of Day),
same gates as Round 3. Screening data is the first 40% of days (498 days for the index micros), validation the
next 40%, and the last 20% is the locked holdout.

Round 4 added four tools so that untested ideas could be tested:

| Tool | What it opened |
|---|---|
| Timing baselines for long-only rules (same direction at a random minute, and on random days; the lower z counts) | Overnight drift, turn of the month, options-expiry week, VIX spike |
| Free public daily data: VIX close (CBOE), 10-year Treasury yield (treasury.gov). A value dated D is used only after D | VIX and yield signals |
| Exits by the clock | Overnight trades |
| Two-leg pairs as one synthetic instrument, with both legs' costs | Index pairs |

## 3. Stage A results (screening data)

A test advances only with 80+ trades, z of 2.0 or more, profit before costs, lift in both halves, and a neighbour
with z of 1.0 or more. "Gross" and "net" are dollars per trade at one contract (one unit for a pair).

| Idea | Markets | Tests | Best z | Worst z | What the numbers say |
|---|---|---|---|---|---|
| `on_drift` 01:00 CT for 2 hours | index | 4 | 0.44 | 0.29 | No better than being long for any other 2 hours. Gross -$1.37 to +$1.68 a trade against $1.50 commission |
| `on_drift` whole night | index | 4 | -0.08 | -0.33 | Loses before costs on all four |
| `on_dip` (after a down day) | index | 8 | 0.86 | -0.34 | Nothing. Best is M2K at +$0.85 net a trade |
| `tom` (turn of the month) | index | 4 | -0.05 | -0.92 | Profitable on MES, MYM and MNQ, but no better than being long at a random minute of the same days |
| `opex` (expiry week) | index | 4 | 0.41 | -0.27 | Nothing |
| `d_trend` (daily trend sign) | all 5 | 10 | 1.59 | -0.33 | MES and MYM at 20 days show z about 1.5; their 60-day neighbours show 0.1 to 0.2, so not a plateau |
| `vix_spike` | index | 8 | -0.07 | -1.60 | Loses on all eight. Buying after a VIX jump was worse than a random day |
| `vix_div` | index | 4 | 0.32 | -0.85 | Nothing |
| `yld_shock` | index | 8 | 1.70 | -1.05 | The 1.25 threshold shows z 0.7 to 1.7 on all four; the 0.75 threshold shows -1.05 to -0.15. Lift is 4 to 28 times larger in the first half than the second |
| `wk_gap_fade` | all 5 | 5 | -0.01 | -1.92 | Loses on all five |
| `wk_gap_go` | all 5 | 5 | **2.09** | 0.03 | MYM passes; MNQ 1.40, M2K 1.03, MES 0.77, MCL 0.03 |
| `pair_rev` (two legs) | 3 pairs | 6 | 1.43 | -0.45 | All six lose before costs (-$0.55 to -$11.89 a unit) and lose $6.55 to $19.39 after |

**1 of 70 advanced:** MYM `wk_gap_go`. 98 trades in 498 days, $13.28 gross and $11.78 net a trade, target first
63% of the time, lift positive in both halves.

Near-misses, not winners, and not to be re-tuned: `yld_shock` k=1.25 (no neighbour, and fading over time) and
`d_trend` n=20 on MES and MYM (no neighbour).

## 4. The one that advanced: MYM `wk_gap_go`

Stage C (screening data, 10 exits): chosen exit stop 0.25 ADR with a target of twice the stop. The 7 bracket and hold-to-close
exits were profitable on screening data; the 3 time exits (30, 60, 120 minutes) lost.

Stage V (validation data, 497 days, walk-forward over the exit plateau):

| Gate | Result | |
|---|---|---|
| 100 or more out-of-sample trades | 98 | FAIL |
| Beats random direction on validation data (z of 2.0 or more) | z 0.06 | FAIL |
| Profit after costs out of sample | -$239 at one contract; -$736 at $300 risk | FAIL |
| Recency (last 252 days) | -$311 at one contract; -$1,162 at $300 risk | FAIL |
| Stress | Profitable under 2x slippage, +$1 commission, late entry and on MES, MNQ and M2K with the fixed exit; **loses $711 with the best 5% of days removed** | FAIL |
| Look-ahead check | Same trades with later data removed | pass |
| Deflated Sharpe 0.95 or more (798 lifetime trials) | 0.00 (0.00 with the textbook spread too) | FAIL |
| PBO 0.50 or less | 0.28 | pass |

6 of 8 gates failed. The lift seen on screening data did not appear on validation data at all. Rejected.

**The book:** no component survived, so no book was built.

## 5. What is left

Claude's list of free strategy ideas is empty. `research/IDEA_BANK_ROUND4.md` section 5 gives the ideas dropped
without a test and why (multi-day holds are impossible on this account; news-day trades are liquidated by
TradeDay; the rest are too rare to judge, or tweaks of closed setups).

What remains are not new free ideas. Each is Connor's call:

| Lever | Cost | Claude's view |
|---|---|---|
| Stop here | $0 | Recommended. 580 tests in four rounds gave fewer hits than chance, and none survived validation. The honest reading is that 1-minute price and volume bars of these five micros hold no edge that survives $1.50 commission and 1 tick a side, at least none that these methods can find |
| Order-flow data (the Round 3 plan) | About $150 for 2 years of `tbbo` on M2K, MYM, MCL | The only route to genuinely new information. 202 trials are left and the draft needs 135. Still a long shot; do the NinjaTrader parity check first |
| A different account type or firm | Evaluation fees | Would not help: no setup beat its baseline on validation data, and that test does not depend on the firm's rules |
| The Deflated Sharpe method question (bar of about 4 a year) | $0 | Worth settling for the record, but it decided nothing in any round: every candidate also failed simpler gates |
| Re-tune near-misses, or relax gates until something passes | $0 | Not recommended. That is how a backtest is fitted to noise, and real money would pay for it |

## 6. Numbers

| | |
|---|---|
| Round 4 trials | 80 of 142 allowed (70 Stage A, 10 Stage C) |
| Lifetime trials | 798 of 1,000 used, 202 left |
| Money spent this round | $0. Databento credits left: $3.68 |
| Outside data | VIX and Treasury yield files, free, in `data/store/external/` (not committed) |
| Python tests | 239 pass (18 new) |
| Run files | `research/runs/2026-12-07-round4/` |

## 7. Decisions made without Connor

Items 88 to 98 in `docs/DECISIONS_NEEDED.md`. The main ones:

- "Exhaust all free strategy options" was read as one more round under unchanged gates, not as permission to
  change gates, re-tune closed setups or open the holdout.
- 142 trials were allowed and 140 kept back, so that the order-flow option stays open.
- Free public VIX and Treasury files were used as signals.
- Long-only rules were judged against random timing in the same direction, taking the stricter of two baselines.
- Two-leg pairs were modelled with stops checked at bar opens and closes (somewhat optimistic; they lost anyway).
- Overnight trades used the daytime cost of 1 tick a side (optimistic; they showed nothing anyway).
