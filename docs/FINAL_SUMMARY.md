# PropKilla: final summary (2026-12-07)

**Research is concluded.** Connor closed it on 2026-12-07 after four rounds. No strategy passed the gates, no
evaluation was bought, and no order was ever placed. The real-data lock is back on
(`real_data_research_confirmed: false` in `config/research.yaml`).

## 1. The goal

A fully automated futures bot that passes a prop-firm evaluation, trades a funded account and earns payouts,
judged after all costs. The test account was TradeDay FastPass 50K End of Day: $3,000 target, $2,000 trailing
drawdown, 50 micros.

## 2. What was built

| Part | Where | What it does |
|---|---|---|
| Data | `data/` | Databento loader with a spend guard (free cost estimate before every download, hard ceiling at the credits, nothing bought twice), Parquet store, contract rolls, CME calendar, synthetic bars for testing, data-quality checks |
| Backtester | `research/backtest/` | 1-minute event loop. Signals fill at the next bar's open; stops are checked before targets; commission and slippage on every trade; positions flattened before the close |
| Strategy funnel | `research/funnel.py`, `compose.py`, `round2.py` to `round4.py` | Pre-registered menus of entry setups, filters, exits and sizing, tested in stages against a matched random baseline, with a trial ledger that counts every variant ever run |
| Validation | `validation/` | Walk-forward, Monte Carlo, Deflated Sharpe on the lifetime trial count, Probability of Backtest Overfitting, stress tests, look-ahead checks |
| Prop-rules simulator | `sim/`, `risk/` | Evaluation and funded stages with the firm's real rules: end-of-day trailing drawdown with intraday breach, consistency rule, contract limits, payouts, and a zero-edge baseline to compare pass rates with |
| Book simulator | `research/book.py` | Several strategies on one account with a shared contract limit and summed worst-case excursions |
| Order-flow pipeline | `research/orderflow.py`, `data/orderflow_loader.py` | Delta, cumulative delta, large trades and book imbalance from tick data, with a look-ahead test. Built and run on a 3-month pilot; no strategy was tested on it |
| Live side (not used) | `live/ninjascript/` | NinjaTrader 8 C# base: order-state reconciler, kill switch, news blocker, with unit tests. Never connected to an account |
| Journal and alerts | `journal/`, `alerts/` | Trade-log schema, NinjaTrader import, backtest-versus-live parity checker, Telegram notifier |
| Tests | `tests/` | 239 Python tests, all passing |

## 3. The four research rounds

All four used the same 5 years of 1-minute bars (to 2026-12-01) for MES, MNQ, MYM, M2K and MCL. The first 40% of
days was for screening ideas, the next 40% for validating them, and the last 20% was a locked holdout that was
**never opened**. Costs were $1.50 per micro round turn and 1 tick of slippage per side.

| Round | What was tried | Tests | Showed lift on screening data | Result on validation data |
|---|---|---|---|---|
| 1 (2026-12-05) | 26 classic intraday setups: opening-range and level breakouts, VWAP, gaps, momentum, reversal, volume patterns | 171 | 2 | 1 reached validation and lost money. Nothing passed |
| 2 (2026-12-06) | New types: cross-market, cross-sectional ranking, overnight sessions, regime switching, machine learning, the Kronos forecasting model, a published intraday-momentum rule | 201 | 3 | 1 reached validation (MNQ noise-area breakout): profitable, but a 28% evaluation pass rate against the 60% needed, and it failed 4 gates and the stress test. Nothing passed |
| 3 (2026-12-06) | A book of low-frequency setups (the 1-trade-a-day rule moved from each strategy to the whole book) | 138 | 1 | Failed 4 of 8 component gates. No book |
| 4 (2026-12-07) | The last free ideas: overnight drift, calendar effects, daily trend, free VIX and Treasury-yield data, the Sunday reopen, two-leg index pairs | 70 | 1 | Failed 6 of 8 component gates. No book |
| **Total** | | **580** | **7** | **0 passed** |

"Showed lift" means the setup beat the same entries taken in a random direction (or, for long-only rules, at
random times) by 2 standard errors. With 580 tests, chance alone would produce about 13 such results. There were
7. Counting every exit, filter and sizing variant, 798 trials were run against a lifetime budget of 1,000.

In plain words: the search found fewer promising results than pure luck would give, and each one that looked
promising on the first half of the data stopped working on the second half.

## 4. What was learned

1. **There is no edge here that these methods can find.** One-minute price and volume bars of the five most
   traded micro futures, with realistic costs, did not yield a rule that held up out of sample. That includes
   several effects with published papers behind them (intraday momentum, overnight drift, turn of the month).
2. **Costs decide.** Many setups were right slightly more often than random, by a few dollars a trade before
   costs. Commission and one tick each way took all of it.
3. **The prop rules are harder than they look.** A trailing drawdown that fails on an intraday dip, plus a speed
   requirement, means a strategy needs a large, steady edge, not a small one. A zero-edge strategy passes an
   evaluation often enough that one pass proves nothing.
4. **The controls worked.** Pre-registration, the locked holdout, the random baseline, the lifetime trial count and
   the validation split stopped several good-looking backtests from being mistaken for strategies. The most
   convincing one (Round 2) would have passed a naive backtest.
5. **The near-misses are noise until shown otherwise.** The noise-area breakout, the yield-shock rule and the
   Sunday-gap rule each looked good in one slice of data and not in the next.
6. **Order-book liquidity in the small micros is thin.** In the pilot, M2K had a median of 3 contracts at the best
   bid and ask, so 1 tick of slippage is optimistic for orders of 10 or more.

Open method questions, recorded and not resolved: how the Deflated Sharpe spread should be measured (as
implemented it demands a Sharpe ratio of about 4 a year; it never decided a result), and the slippage model for
multi-contract M2K orders.

## 5. Total spend

| Item | USD |
|---|---|
| Databento data, paid from account credits (5 years of 1-minute bars $52.21, tick pilot $5.39, small early downloads) | 58.31 |
| Evaluation fees | 0.00 |
| Other paid services | 0.00 |
| **Total** | **58.31** |

$3.68 of Databento credits remain; they expire about 2027-01-13. Every download is listed in
`docs/DATA_SPEND.md`.

## 6. What would be needed to resume

The only untested source of new information is order flow (who is buying and selling at the bid and ask). The
preparation is done; the testing is not.

1. **Connor reopens research**: set `real_data_research_confirmed: true` and log the decision.
2. **Parity check first** (cents of data plus one recorded NinjaTrader sim session): confirm that delta computed
   from NinjaTrader's own tick feed matches delta computed from Databento ticks. If they disagree, a strategy
   researched on one cannot be traded on the other. Design note: `docs/ORDER_FLOW_NINJASCRIPT.md`.
3. **Buy data**: about $150 for 2 years of `tbbo` on M2K, MYM and MCL (`docs/ORDER_FLOW_COSTS.md`). MNQ and MES
   cost $33 to $55 a month each and are out of reach at that budget. This would be the first real cash spent.
4. **Run the drafted idea bank** (`docs/ORDER_FLOW_IDEA_BANK_DRAFT.md`): 7 setups, 135 trials. 202 trials are left,
   so this fits once and cannot be repeated.
5. **Settle the two method questions** in section 4 before reading any result.
6. Anything that passed would still need: the locked holdout (one look), a NinjaScript implementation, a sim run
   with zero reconciler incidents, and only then an evaluation purchase.

Claude's honest estimate is that this remains a long shot.

Housekeeping still open from the first session: rotate the old Tradovate secret from the previous bot, fix line 1
of `.env`, compare the spend ledger with the Databento portal, and back up the repo.

## 7. Where to read more

| Document | Content |
|---|---|
| `docs/RESEARCH_REPORT_2026-12-06.md`, `..._ROUND2_...`, `..._ROUND3_...`, `..._ROUND4_2026-12-07.md` | Full results of each round |
| `research/IDEA_BANK*.md` | Every idea, pre-registered before its results |
| `docs/DECISIONS_NEEDED.md` | Every choice Claude made without Connor (98 items) |
| `docs/KNOWN_ISSUES.md` | Known limitations and errors |
| `CLAUDE.md` | Rules, firm constraints and the decisions log |
