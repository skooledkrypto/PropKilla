# PRIOR BOT REVIEW: NinjaKing

Reviewed 2026-12-01. Source: `reference/NinjaKing` (gitignored, read-only). 60 commits, 2026-05-01 to 2026-10-08.
NinjaKing is history and a reference only. It is not a base for PropKilla and its architecture is not to be copied.

How this was produced: two read-only passes over the repo (code, all 60 commit messages, docs, logs, the trade
database, fill ledgers), plus spot checks by Claude of the retirement commit, the balance feed, the key commit
messages and the look-ahead code. Nothing in the old repo was run or changed. Items marked "(not re-checked)" come
from the passes without a second look. Paths below are relative to `reference/NinjaKing/`.

## 1. The short version

- **No evaluation passed.** The retirement commit (`2f5d211`) says: "Multiple prop-firm evaluations attempted over
  several months; none passed. Live tracked record ended at -25.5R with no demonstrable edge."
- **The -25.5R figure is not reliable.** About 13R of it comes from two journal rows whose exit prices were taken
  from stale files after the bot died with a position open. The real balance feed moved about -$83 over the same 23
  trades, against -$1,715 in the journal. A rough correction is about -9R (this correction is an inference).
- **No rule breach is recorded.** The last balance feed (2026-08-21) shows 53,336.24 against a floor of 51,683.66.
  How each evaluation actually ended is not in the repo. Connor's firm dashboards or emails would settle it.
- **The headline backtests were wrong three ways:** tuned and reported on the same data, no commission or slippage
  until 2026-07-08, and a look-ahead on the 4-hour trend filter (section 4). The old project retracted them itself:
  "the 88% backtest was overfit" (`13170dc`), "almost every 'robust' edge was a cost artifact" (`7af8a47`).
- **The execution layer failed repeatedly**, mostly through the Python-to-NinjaTrader file bridge (section 5).
- **Verdict:** both strategy and execution failed. No strategy ever showed an edge that survived honest testing,
  and the execution layer was unreliable enough that live results cannot measure the strategies either.

## 2. Strategies

### A. MNQ sweep, displacement, fair-value-gap entry (live May to early July 2026)
Files: `start_ninjakng.py`, `analysis/h4_bias.py`, `analysis/m5_entry.py`, `analysis/confluence_scorer.py`,
`execution/risk_manager.py`, `ninjakng_bridge/NinjaKingStrategy.cs`. 5-minute entries with 1-hour and 4-hour context.

| Part | Rule |
|---|---|
| Sessions (ET) | London 03:00-05:00, pre-NY 06:30-09:30, NY open 09:30-11:30, afternoon 13:30-15:30. No entries from 16:30; flat at 16:30 |
| 4-hour bias | Net breaks of the last 10 swing levels over 30 bars, plus EMA20/50 and RSI14 agreement. Must not be neutral |
| Sweep | In the last 3 bars, a wick at least 5 points beyond a level with the close back inside. Levels: opening range 09:30-09:35, overnight high/low, round 100/50, previous-day high/low, weekly open |
| Displacement | 3+ bars with body at least 60% of range, or one bar with body at least 75% and 20 points; total move at least 20 points |
| Entry price | Midpoint of a 3-bar gap of at least 3 points, else order-block midpoint, else 50% retracement. Sent live as a market order |
| Score | Weighted checklist (bias, structure, sweep, displacement, levels, VWAP distance). Trade only at 90+ and the session threshold (90 to 93) |
| Stop | Swept level plus or minus max(5 points, 0.5 ATR14) |
| Target | One limit at 1.5R. Earlier: 25% at 1.5R, half the rest at 3R, rest at 5R, breakeven at 1R |
| Size | 0.5% of balance per trade, grade and session multipliers, cap 5 MNQ |
| Filters | 2-loss 30-minute pause, 6 trades per session, news plus or minus 2 minutes, restricted events plus or minus 15 minutes, stale-entry and entry-gap checks, duplicate-setup check |

Stop caps were changed many times (80 points, then 20/30/25/40, then ATR-based), four times in one day on 05-25.

### B. EMA bounce fallback (MNQ, shelved)
`analysis/ema_bounce_scanner.py`. Long when the 4-hour trend is up and a 5-minute bar pulls back to within 8 points
of the 4-hour EMA20; stop beyond the EMA by max(5, 0.3 ATR); target 1.5R. Disabled in `config.py` with the note
"45% WR failed live validation".

### C. ATR-normalised sweep, multi-instrument (live 2026-07-14 to 08-21; the final strategy)
Files: `run_multi.py`, `instruments.py`, `backtesting/run_multi_instrument.py`. Traded MCL, MYM, MGC, MES.

| Part | Rule |
|---|---|
| Trend | 4-hour close above EMA20 above EMA50 with RSI at least 50 (mirror for shorts) |
| Level | Highest high / lowest low of the prior 72 five-minute bars |
| Entry | Price pokes at least 0.10 ATR beyond the level and closes back inside, with a rejection of at least 0.35 ATR, inside a session window, in the trend direction. Market order |
| Stop / target | Stop at 2.0 times the base risk (extreme plus 0.50 ATR); target 3R; flat at 16:30 ET. No breakeven or trailing |
| Size | 0.5% of a fixed $50,000 per trade, capped per instrument |
| Filters | Session window, news plus or minus 2 minutes, 300 s between entries, 3 concurrent positions, fresh balance feed |

### D. Research-only (never live)
Twelve MNQ candidates in `backtesting/strategy_research.py` (VWAP reversion, opening-range breakout, order-block
retest, EMA pullback, range fade, momentum, time of day, volatility expansion and others), plus opening-range
variants, trend and fade scripts, an ES intraday-momentum test, a crypto screen and per-bar ML models.
The old project's own conclusion: "Nothing cleared the bar." Only the opening-range breakout was positive in both
windows (34 out-of-sample trades, profit factor 1.47), which is far too few trades to mean anything.

### AI go/no-go trade gate
- Called Anthropic's API (`claude-sonnet-4-6`) with a text description of the setup: session, bias, sweep,
  entry/stop/target, indicators, score, account status. No image.
- Returned GO / NO_GO / WAIT with a confidence. It was a hard veto: trade only on GO with confidence 80+.
- If the call failed it returned WAIT, so the trade was skipped.
- The prompt told the model it only sees A+ setups and that the "win rate target is 75%+".
- **It was never part of any backtest**, so every backtest number describes a strategy that was not the one traded.
- No A/B test exists and vetoed setups were never tracked. Of 1,323 ten-second scan cycles that reached the AI,
  758 were GO but blocked downstream, 540 NO_GO, 18 WAIT, 7 GO and traded.
- The old project's own later verdicts: the gate "has historically been a net negative contribution" (analysis not
  in the repo) and AI on the trigger was "tested every way, rejected by evidence". The final runner dropped it.

### Vision-model (VLM) filter
- **Never in the live path.** It exists as an offline test (`backtesting/llm_chart_eval.py`) and a manual tool
  (`tools/chart_copilot.py`).
- The test sent a 70-bar 5-minute chart image with EMAs, VWAP and the swept level, and asked for go/no-go.
- Recorded result: AUC 0.474 on 39 charts, which is a coin flip. The old project called it "dead". Raw outputs are
  not in the repo.

## 3. Results found

### Backtests
| Claim | Where | What it really was |
|---|---|---|
| 76% win rate, 408 trades, +$131k | `4183c7d`, `docs/SPRINT_PLAN.md` | Tuned and reported on the same 16 months; only a 0.25-point spread as cost |
| 83% to 88% win rate, profit factor 6 to 10.5 (290 to 399 trades) | `01ae5d2`, `b13b155`, `4e0d7b7`, `efd6266` | Same data re-tuned again. Later walk-forward: profit factor 0.93, t = -0.42. Not reproducible from the final code |
| MCL "robust edge", t = 2.66 | `13170dc` | Five days later with realistic costs: t = -0.07 |
| 24-market screen, 11 "robust" | 2026-07-13 screen | With 2 ticks and commission only HO, RTY, YM survived |
| 2x stop / 3R exit, 37% to 44% win rate, positive expectancy | 2026-07-13 and 07-17 reports | Exit picked from a 16-combination grid on CL, then "validated" on the same dates. The "5-fold walk-forward" trains nothing: it is a sub-period check |
| Evaluation pass Monte Carlo: 51% to 86% at 0.25% risk | 2026-07-17 report | Built on the backtest trades above; drawdown checked at end of day only |

Under the old exit ladder a trade that banked 25% at 1.5R and then stopped at breakeven was counted as a win,
which inflated the win rate. The number of parameter combinations searched was never recorded.

### Live
| Period | Trades | Wins | Journal P&L | Notes |
|---|---|---|---|---|
| MFFU, MNQ, May | about 3 | 1 bot loss, 1 manual win, 1 corrupt record | not usable | Bridge down on many days |
| TradeDay, MNQ, June to early July | 3 | 1 | -$576.50 | Plus an untracked 10-contract orphan position that happened to make about +$3,570 |
| TradeDay, multi-instrument, 07-14 to 08-21 | 23 | 4 | -$1,714.90 (-25.5R) | 15 stop-outs, 8 flat-close or manual exits, **zero targets hit**. Real balance change about -$83 |

By market for the 23: MCL 3 of 11, MES 0 of 8, MYM 0 of 3, MGC 1 of 1. Only two entry fills were ever measured
for slippage (14.63 points against and 3.12 points in favour, both MNQ).

## 4. Why the backtests could not be trusted

1. **Look-ahead on the 4-hour filter (confirmed by reading the code; not mentioned anywhere in the old repo).**
   Higher-timeframe bars are labelled at their open, and the lookup includes the bar still forming
   (`backtesting/backtest_engine.py:118, 333-341`; `backtesting/strategy_research.py:213-230`). Each 5-minute bar
   therefore saw the final close, EMA and RSI of a 4-hour bar up to four hours before it finished. This feeds the
   trend filter of strategies A and C and the ML features, so every backtest of them is contaminated.
2. **In-sample tuning.** Parameters were tuned and results reported on the same data, repeatedly.
3. **Costs.** No commission or slippage before 2026-07-08. When added, the edges disappeared.
4. **Fill model.** Strategy A's backtest assumed a fill at the computed entry price without checking that price
   traded there; live used a market order. The old plan itself shows 41.7% win rate for immediate entry against
   75% to 78% for assumed-price entries.
5. **Backtest and live were different systems.** The AI veto, the end-of-day flatten and the live entry type were
   not in the backtests.

## 5. Failures and likely cause

| Failure | Verdict | Evidence |
|---|---|---|
| MFFU evaluation (May) | **Unclear** | Only 2 or 3 bot trades. Bridge down on many days, duplicate entries (three 4-lot entries in 44 seconds on 05-07, bot logged a $996 daily loss), rejected stops, a corrupt 9-lot record. The strategy's claimed edge was later called overfit. How the account ended is not recorded |
| TradeDay, MNQ phase (June to 07-08) | **Both, execution dominant** | 06-04: 15 contracts with an inverted take-profit (direction inferred from stop position; file read/delete race). 06-11: shared heartbeat file hid a dead chart. 07-06: orphaned 10-lot position. The old project wrote "The execution and accounting layer cannot be trusted". Strategy side: walk-forward profit factor 0.93 |
| 07-06 orphaned position | **Execution** | A stale flatten-request file flattened a new short; its pending brackets were not cancelled and filled, building a 10-lot long nobody tracked for about 3 hours. Bot reported -$746.50; reality was about +$3,570. Reproduced in `tests/test_reconciliation_sim.py`. The windfall then raised the target to $7,850 under the consistency rule |
| Kill switch on wrong numbers (to 07-08) | **Execution** | Python reconstructed P&L from sampled bar closes; the balance monitor had been reading a $100k sim account |
| Multi-instrument phase (07-14 to 08-21) | **Unclear, leaning strategy** | Strategy: 15 clean stop-outs, 0 targets in 23 trades, edge was cost-fragile and tuned in-sample with look-ahead. Execution: lost sessions (news check bug, bars stamped in Pacific time against Eastern session windows, 1-minute bars read as 5-minute), two silent crashes with open positions, 7 exits missing from the ledger, a missed end-of-day flatten on 08-18. 23 trades is too few to judge a 40% win-rate system |
| Not passing TradeDay | **Unclear** | No breach recorded. Target raised to $7,850; at 1-contract size the old project estimated "~1.5 years away"; a deadline existed. Outcome not in the repo |
| AI trade gate | **Strategy (no evidence of value)** | Never backtested, never A/B tested, called a net negative by the old project, removed from the final runner |
| VLM filter | **Strategy (tested, no skill)** | AUC 0.474 on 39 charts; never live |
| EMA bounce | **Strategy** | Disabled after "45% WR failed live validation"; details not recorded |

### How the bridge broke
Python decided and sized; NinjaTrader owned orders and the real position. They talked through text files
(a pending-signal file, a flatten-request file, state, heartbeat and fill files). It failed through:
two sources of truth for position and P&L; files shared across instruments; non-atomic read-then-delete; stale
files acted on; order cancels assumed to be instant; constants duplicated in two languages and drifting (the stop
cap lived in three places); no timezone or bar size carried in the files; either process dying without the other
noticing; and C# that could not be tested outside NinjaTrader, so a fix went live with its sim checklist unsigned.

This matches the lesson already in `CLAUDE.md`: no two-language bridge in the live bot.

## 6. Salvage list (nothing ported yet)

| Item | Where in NinjaKing | Where it would fit in PropKilla | Note |
|---|---|---|---|
| Real incident scenarios as reconciler test cases: flatten that leaves brackets working; stale flatten request; inverted take-profit; quantity above the cap; duplicate entries on one setup; ghost position at startup; process death with an open position | `tests/test_reconciliation_sim.py`, `tests/test_position_gate.py`, `docs/POSITION_INTEGRITY_FINDINGS.md` | `live/ninjascript` reconciler tests | Rewrite as tests against our reconciler. Several are already covered; check each |
| Kill switch must read the real account balance, never reconstructed P&L, and block trading when the feed is stale | `tests/test_ground_truth_gate.py`, `tests/test_live_pnl_not_reconstructed.py` | Kill switch; `KNOWN_ISSUES.md` item 5 | Same concern we already list. Their cases make good tests |
| FIFO realised P&L from the execution ledger, deduplicated on execution id | `execution/executions_ledger.py`, `tests/test_executions_ledger.py` | `journal/` | Idea and test cases only |
| Journal must never record a guessed exit price | Incidents of 08-13 and 08-20 | `journal/` import and compare | Mark unknown exits as unknown |
| Bugs that had no test in the old bot: wrong direction, timezone shift, bar-size mismatch, missed end-of-day flatten | Section 5 | Reconciler and strategy-base tests; sim checklist | Add explicit cases |
| Stop caps and filters in ATR multiples, not points, across instruments | `config.py:138-144` | `research/strategies` | Design lesson |
| Win rate is a vanity metric; breakeven-at-1R destroyed expectancy; record the number of variants tried | `f8c46ff`, old research docs | Already in our validation rules | Confirms current approach |
| Hardcoded 2026 news and restricted-event lists | `data/news_filter.py`, `data/restricted_events.py` | News blocker CSV | Check dates against an official calendar first |
| Already-paid Databento 1-minute data: ES, NQ, RTY, YM, GC, CL (and 20 other roots), 2024-01-01 to 2026-08-20 | `backtesting/.cache/dbn_*_1m.csv` | Possible free cross-check data | Full-size contracts, front-month continuous with no roll adjustment, Eastern time without a zone. Connor decides whether to use it (see `DECISIONS_NEEDED.md` D22) |
| Opening-range breakout was the only old research candidate positive in both windows | `shared/reports/strategy_research_final.md` | Weak prior only | 34 trades, flawed backtester. Not evidence |

Not worth keeping: the file bridge, the confluence score, the AI gate and prompt, the VLM filter, the old
backtesters (look-ahead and fill model), and the old pass simulator (end-of-day equity only).

## 7. Security findings (names only, no values)

No `.env` file is in the clone and no API key, password or bot token was found as a literal in the current files.
Credentials were read from environment variables. `reference/NinjaKing` is excluded from PropKilla's git
(`.gitignore`: `reference/*`), and nothing under `reference/` is tracked except `reference/README.md`.

| What | File | Variable | Status |
|---|---|---|---|
| **64-character secret literal** | `data/tradovate_client.py` line 154 **at commit `b60e4fc` (2026-05-03)** | `sec` | Removed from the current file but still in the old repo's git history. The old repo has a GitHub remote, so treat it as exposed: **rotate the Tradovate API secret** |
| Prop account identifier | `config.py` line 16 (tracked since `0273969`) | `PROP_FIRM_ACCOUNT` | Literal. An identifier, not a login |
| Partial account prefix | `staging/v12_bundle/DEPLOY_V12.md` step 10 | (text) | Partial identifier (not re-checked) |
| App and device identifiers | `data/tradovate_client.py` lines 32-34, 183, 197 | `APP_ID`, `APP_VERSION`, `DEVICE_ID`, `deviceId` | Literals. Low sensitivity |
| Trade database | `logs/ninjakng.db` | n/a | Holds trades and balances. The account identifier string was not found in it |

Environment variable names the old bot used (rotate any that are still live and were ever shared):
`ANTHROPIC_API_KEY`, `DATABENTO_API_KEY`, `TRADOVATE_USERNAME`, `TRADOVATE_PASSWORD`, `TRADOVATE_ACCOUNT_ID`,
`TRADOVATE_SEC`, `TRADOVATE_CID`, `TRADOVATE_TOKEN`, `TRADOVATE_DEVICE_ID`, `TRADOVATE_ENV`.

Limits of the scan: pattern-based over text files up to 5 MB and over every added line in git history. Binary
files other than the database were not inspected.

## 8. Open questions only Connor can answer
- How did the MFFU evaluation end, and how did each TradeDay evaluation end (breach, expiry, or cancelled)?
- How many evaluations were bought in total, and what did they cost?
- Is the old GitHub repository public or private?
