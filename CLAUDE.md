# Project: PropKilla

Read this whole file before doing anything.

## Rule #1 for Claude: Connor makes the decisions
- Nothing in the "Open decisions" section is decided. Do not pick for Connor, and do not write code that quietly assumes an answer.
- When a decision is needed, present the options, the evidence (data, backtest results, firm rules) and the trade-offs, then **ask**. Recommending is fine; deciding is not.
- Research should produce evidence for decisions, not start from them. Example: test strategies across many markets instead of choosing a market first.
- When Connor makes a decision, record it in the "Decisions log" with the date and the reason.

## Goal (stated by Connor)
**Make money.** PropKilla is a fully automated futures trading bot built to pass prop firm evaluations, trade funded accounts and earn payouts. **No manual trading at any stage.**

Because real money is on the line, every component is judged by one question: does it raise the odds of profitable payouts after all costs (evaluation fees, data, platform, commissions, slippage)? Anything that only looks good in a backtest doesn't count.

## Open decisions (NOT decided)
| Decision | Options on the table | What would settle it |
|---|---|---|
| Markets/instruments | Any futures the firm permits (e.g. micros: MNQ, MES, MYM, M2K, MGC, MCL, others) | Strategy research across all candidates |
| Strategy type | Open: breakouts, mean reversion, trend, regime-filtered, others | Out-of-sample testing |
| Timeframe / session | Open | Research |
| Prop firm | TradeDay (Connor showed its plan page), MFFU, FundedNext Futures, others. Connor has previously used MFFU and TradeDay | Research results first. TradeDay automation is already confirmed. Fees, payouts and why past accounts ended are deferred until a strategy passes the research gates |
| Plan / account size / drawdown type | e.g. TradeDay 25K Intraday vs End of Day, other sizes | Strategy's drawdown profile from research |
| Live platform | NinjaScript in NinjaTrader (Tradovate or Rithmic connection), other firm-supported platforms | Firm rules + strategy needs |
| Research tools | Python + Databento (proposed), NautilusTrader or a simpler backtester, others | Connor's choice |
| Budget cap | Connor to set | Connor |
| Pass/fail thresholds for a strategy | Connor to set (proposals below) | Connor |

## Hard constraints (from official firm pages, checked Dec 1, 2026; re-verify before relying on them)
These apply only if that firm is chosen.
- **TradeDay:** own automated systems only, on a supported platform (NinjaTrader, Tradovate, TradingView, Jigsaw, Quantower). No bots purchased from third parties. No platform API access is given to traders. Max 200 trades per day. No trading from an external or slow data feed. No queue-gaming of the simulated matching engine. No coordinated or opposing trades across accounts. Shared bots across multiple users → all accounts shut down.
- **TradeDay 25K plan page (screenshot):** $1,500 profit target, $1,000 trailing max drawdown, 2-contract position limit (minis vs micros unconfirmed; simulated under both readings), 30% consistency, 5 minimum trading days. Intraday or End of Day drawdown offered.
- **TradeDay FastPass 50K End of Day (tradeday.com and its help centre, checked 2026-12-01; profile `config/firms/tradeday_fastpass_50k_eod.yaml`):** evaluation: $3,000 target, $2,000 trailing drawdown calculated end of day (an intraday dip below the level still fails the account; the level stops trailing at the starting balance), 45% consistency (a larger day raises the profit needed, it does not fail), 3 minimum trading days (one page says none), 5 contracts or 50 micros, no time limit, flat 10 minutes before the close (TradeDay liquidates at 15:50 CT), positions liquidated around tier-1 news, $99 one-time fee on the sale price ($248 listed beside it), no activation fee. Funded Sim: same $2,000 EOD drawdown, 45% consistency, payouts need 5 profitable days of at least $150, $250 minimum and $1,500 maximum per cycle, 80/20 split (90/10 in Funded Live), 2 contracts or 20 micros plus 1 contract per $2,000 of profit. Not found on official pages: commissions, daily loss limit, payout frequency, what the drawdown does after a payout.
- **MFFU:** own automated strategies allowed if they don't exploit simulated fills; no HFT; live automation must follow CME guidelines; no tight-bracket or no-slippage exploitation; no copying between traders or shared devices.
- **FundedNext Futures:** EAs/bots allowed in Challenge and funded accounts; no latency abuse or order flooding; no setup support.
- **Tradeify:** bots allowed with proof of sole ownership and a live video; cannot use the same bot at other firms; no HFT; payouts require >50% of trades and >50% of profit from trades held over 10 seconds.
- **Topstep:** API bots are not allowed in the Live Funded Account. Connor ruled Topstep out.

## Reference repos and tools (options, not decisions)
Clone references into `reference/` (shallow, `--depth 1`). Read them for patterns; check each license before copying code (no license = read only). Never copy a strategy from them as-is.

**Futures / prop execution**
- https://github.com/TexasCoding/project-x-py: async Python SDK for ProjectX/TopstepX. Reference for order and position tracking (Topstep itself is ruled out).
- https://github.com/rundef/projectx-api: lighter ProjectX SDK, same use.
- https://github.com/MadeByDiesel/ProjectX-Trading-Bot: full MNQ bot on ProjectX. Reference for bot structure: config, reconnects, end-of-day flatten.
- https://github.com/liteoj/async_rithmic: Python client for Rithmic. Only relevant if a chosen firm allows Rithmic API access (TradeDay does not give API access; Bulenox charges $100/mo for third-party Rithmic tools).
- https://github.com/tradovate/example-api-trading-strategy: Tradovate's official API example (JS). Prop accounts usually have the API disabled.

**Backtesting / data**
- https://github.com/nautechsystems/nautilus_trader: event-driven backtester with a Databento adapter; same code for backtest and live.
- Databento (https://databento.com): CME historical data; $125 free credits for new accounts. Research only; may not be a live signal source at TradeDay.

**Prop rules / risk**
- https://github.com/wteja/propfirm-calculator: drawdown, profit target and consistency math. Reference for the prop-rules simulator and kill switch.
- https://github.com/LuxAlgo/prop-firm-sim (MIT): Monte Carlo pass-rate simulator with custom rule specs, trade-list CSV input and an MCP server. Limitation: equity is only checked at trade close, so it understates trailing-drawdown risk. Our own simulator must model intraday excursions.
- https://github.com/benediktille-design/prop-firm-zero-edge (no license, read only): research showing a **zero-edge** strategy passes futures evals about 17–26% of the time. **Passing one evaluation is NOT proof of edge.** Use it as the baseline: a strategy must beat the zero-edge pass rate by a wide margin in simulation.
- https://github.com/gabrielee5/prop-firm-simulator: challenge + funded expected-value analysis (pass rate × payout value − fees). Reference for judging whether an evaluation is worth buying.
- Risk Guardian (free NinjaTrader 8 AddOn, eltraderfinanciado.com): account-level guard for EOD/intraday trailing drawdown, consistency, trades per day, mandatory close time and news blocks; stops automated strategies and locks the account when a limit is hit. Option for a second, independent safety layer beside the bot's own kill switch. No public repo found; verify license and TradeDay rules support before using.

**NinjaTrader 8 execution frameworks (if NinjaScript is chosen)**
- https://github.com/MicroTrendsLtd/NinjaTrader8 (MIT, ATSQuadroStrategyBase): unmanaged-mode trade engine base with overfill prevention and multi-bracket exits. Slow development; study it, don't depend on it blindly.
- https://github.com/gjh33/SmartStrategies (MIT): NT8 strategy framework with trade tracking and automatic order management. Not fully reviewed; check commit activity first.
- NinjaTrader docs, Unmanaged Approach and SampleOnOrderUpdate: official reference for order-event handling. Known gotcha: on Rithmic, execution and position events arrive on separate feeds and can come out of order. The reconciler must handle that.

**Validation / overfitting detection**
- https://pypi.org/project/deflated-sharpe/: Deflated Sharpe Ratio. Corrects for how many variants were tested.
- https://github.com/esvhd/pypbo: Probability of Backtest Overfitting (CSCV), probabilistic Sharpe, minimum track record length.
- https://github.com/polakowo/vectorbt: fast vectorized backtests and walk-forward optimization for screening many ideas and markets quickly (alternative to NautilusTrader for the screening stage).
- Rule: record the number of variants tried for every strategy (needed for the Deflated Sharpe).

**Journal**
- https://github.com/Eleven-Trading/TradeNote (GPL-3.0, self-hosted, ~900 stars) or https://github.com/LuxAlgo/trade-journal (MIT, SQLite): trade journals for reviewing live results against the backtest.

**Rejected (do not use)**
- Paid or marketplace "bots", "90% accurate" signal sellers, Fiverr/freelancer bridges: banned at most firms (third-party bots) and unverifiable.
- TradingView-webhook middlemen (TradersPost, PickMyTrade, CrossTrade) as the bot itself: third-party ATS, which TradeDay forbids.
- CSV/file-bridge bots (e.g. Python writing signals for NinjaTrader to read): the bridge pattern that broke the previous bot.

**AI trading stack (from Miles Deutscher's setup guide)**
- https://github.com/HKUDS/Vibe-Trading: strategy idea screening with a 450+ alpha library (stocks/crypto data; use as an idea source, then retest on futures).
- https://github.com/shiyu-coder/Kronos: candlestick forecasting model; test as an optional entry filter on held-out data.
- https://github.com/Jakeschincariol/day-trader-skill: the Time Machine method (replay a setup on every past day; how often did the target hit before the stop).
- https://github.com/tradermonty/claude-trading-skills: market-regime detection, drawdown circuit breaker, pre-trade gate, trade journal and post-mortem patterns.
- https://github.com/mvanhorn/last30days-skill: sentiment research (low relevance to the bot).
- https://github.com/ZhuLinsen/daily_stock_analysis: reusable Telegram alert pattern for bot notifications.
- https://github.com/TauricResearch/TradingAgents (0.7.x branch): multi-agent stock rating (low relevance; token-heavy).

## Things that are true regardless of firm (engineering requirements, not strategy choices)
- Backtests must include commissions and slippage (values configurable).
- The live bot must enforce the chosen firm's drawdown, daily loss, consistency and contract limits in code, with a kill switch that acts before a limit is hit.
- Order-state reconciler: after every order event, verify the actual position and working orders match the expected state; if not, flatten, cancel, disable, alert. Unit-test wrong direction, missing or corrupted stop, inverted take-profit, orphaned brackets and partial fills. (Lesson from the previous bot.)
- Avoid a two-language bridge in the live bot if possible. The previous bot's worst bugs came from Python and C# disagreeing about state. Raise it with Connor if a design needs one.
- Validation must use data the strategy never saw (walk-forward or holdout), not one in-sample window.

## Proposals awaiting Connor's approval (defaults only if he approves)
- APPROVED 2026-12-05: commission $1.50 per micro round turn and 1 tick of slippage per side.
- APPROVED 2026-12-05 (with the speed, activity and recency gates added): a strategy advances only if profitable after costs out-of-sample, ≥ 200 out-of-sample trades, passes ≥ 60% of Monte Carlo simulated evaluations under the chosen firm's rules.
- Daily profit cap at 25% of the profit target (buffer under a 30% consistency rule).
- Sim-account run with zero reconciler incidents before buying an evaluation.

## Suggested build order (Connor can reorder)
1. Data access for many candidate markets
2. Backtest harness with costs
3. Validation tools (walk-forward, Monte Carlo, prop-rules simulator)
4. Strategy research across markets → present results to Connor for decisions
5. Live platform implementation (after Connor picks firm and platform)
6. Reconciler, kill switch, sim run
7. Evaluation purchase (Connor's call)

## Decisions log
| Date | Decision | Reason |
|---|---|---|
| 2026-12-01 | Fully automated, no manual trading at any stage | Connor's requirement |
| 2026-12-01 | Topstep ruled out | API bots not allowed on Live Funded Account |
| 2026-12-01 | Project name: PropKilla | Connor |
| 2026-12-01 | Purpose: making money (payouts), not research | Connor |
| 2026-12-01 | TradeDay: local automation already confirmed by TradeDay (from Connor's previous account). The question is closed; the firm choice itself is still open | Connor |
| 2026-12-01 | Strategy first: no evaluation purchases or firm spending until a strategy passes the research gates. Firm questions about fees, payouts and why past accounts ended are deferred until then | Connor |
| 2026-12-01 | Unknown firm rules that affect simulation (25K contract limit minis vs micros, intraday dip below the EOD floor, flat-by time, drawdown lock at starting balance) are config options (`unknown_rules` in the firm YAML). The simulator reports both readings side by side and flags any strategy that only passes under the generous one. Do not wait on TradeDay for these | Connor |
| 2026-12-01 | No research on real data until Connor has confirmed the search budget, pass/fail gates and cost assumptions. Enforced in code: `real_data_research_confirmed` in `config/research.yaml`, which only Connor sets | Connor |
| 2026-12-01 | TradeDay 25K fees from the plan page: $99 regular, $39.60 sale price, no activation fee. Payout rules still unknown | Connor |
| 2026-12-01 | Databento spend rules: $61.99 of historical credits (expire about 2027-01-13); never go past the credits into paid usage; free cost estimate before every download; ask Connor before any download over $5; everything goes to the local Parquet store and nothing is bought twice; running total in `docs/DATA_SPEND.md`. Enforced in `data/spend.py` with limits in `config/data_spend.yaml`. The project spend cap itself is NOT set yet | Connor |
| 2026-12-01 | The old bot at `reference/NinjaKing` is read-only history and a reference only, not a base. Its architecture is not to be copied into PropKilla. Its previously failed approaches stay out of the first research run | Connor |
| 2026-12-01 | Overnight research run: the only gate profile is TradeDay FastPass 50K End of Day (`tradeday_fastpass_50k_eod`). A winner must pass every gate under the strict readings. This is the plan for this run; the firm/plan choice for buying an evaluation is still open | Connor (overnight instruction) |
| 2026-12-01 | Overnight run universe: only TradeDay-permitted CME/CBOT/NYMEX/COMEX futures. Micros MES, MNQ, M2K, MYM, M6E, MCL, MGC, SIL; full-size contracts only if they pass the feasibility screen (`docs/FEASIBILITY.md`). No stocks, ETFs or crypto | Connor (overnight instruction) |
| 2026-12-01 | No paid API calls other than Databento downloads. No LLM API calls inside the research loop | Connor (overnight instruction) |
| 2026-12-01 | Strategies are built by staged composition: entry setup + up to 2 context filters + exit template + daily risk rules, in stages A to D on screening data, with the whole menu and the total trial budget pre-registered in `research/IDEA_BANK.md` before Stage A. Every combination tested counts toward the Deflated Sharpe. Never search all combinations | Connor (overnight instruction) |
| 2026-12-01 | Overnight run rules: the last 20% of each instrument's data is a holdout and stays locked; gates and trial budget never change mid-run; a near-miss is never reported as a winner; code and reports are committed, never data or `.env` | Connor (overnight instruction) |
| 2026-12-01 | NOT decided (left blank in the overnight instruction, so not logged as decisions): the dollar pre-approval for 1-minute data, the number of years to buy, the screening/validation split, and whether the instruction counts as Connor's confirmation for `real_data_research_confirmed` | Claude's note; Connor to fill in |
| 2026-12-02 | Overnight research run cancelled: halt, no more research for now. No 1-minute data bought, the split not chosen, the real-data lock stays false, simulator horizons to be revisited later | Connor (the night had already passed) |
| 2026-12-02 | Real-data lock opened: `real_data_research_confirmed: true` in `config/research.yaml`. Claude made the edit on Connor's direct typed instruction; the decision is Connor's | Connor |
| 2026-12-05 | Halt lifted. Unattended research run ordered: FastPass 50K EOD only, full funnel on MES, M2K, MYM, MCL and MNQ (MGC stays out). `real_data_research_confirmed` stays true | Connor (typed instruction) |
| 2026-12-05 | FastPass 50K EOD profile uses the plan-page numbers Connor gave: $99 sale / $248 regular one-time fee; evaluation $3,000 target, $2,000 trailing drawdown END OF DAY, 5 contracts (50 micros), 45% consistency, 3 minimum days; funded $2,000 EOD drawdown, 45% consistency, 5 days to payout, 5 profitable days of $150+, $250 minimum and $1,500 maximum payout, 80/20 split, 2 contracts (20 micros) +1 per $2,000 of EOD profit | Connor |
| 2026-12-05 | (SUPERSEDED 2026-12-06: an intraday dip is now a hard fail.) Drawdown is END OF DAY: the floor is checked and trailed only at the session close. An intraday dip below the floor is NOT a gate; it is an information column. No daily loss limit. Drawdown lock: both readings reported, headline = the floor keeps trailing. Flat-by time unchanged. QuickPay and intraday profiles disabled | Connor |
| 2026-12-05 | (SUPERSEDED 2026-12-06: now 39 trading days.) SPEED GATE: the evaluation must pass within 21 trading days; the pass-rate gate is measured on that horizon and a later pass is a fail. Funded stage simulated for 60 trading days | Connor: pass evaluations fast |
| 2026-12-05 | (SUPERSEDED 2026-12-06: now 1 trade per day on average.) ACTIVITY FLOOR: a strategy must trade on at least 60% of trading days on validation data | Connor |
| 2026-12-05 | RECENCY GATE: a winner must be profitable after costs on the most recent 12 months of validation data | Connor |
| 2026-12-05 | Sizing: per-trade risk of $200, $300 or $400 (slippage included), tested for every market as part of the Stage C risk rules; evaluation size up to 50 micros, funded size at the funded limit. Funded results reported separately; strategies that only work at evaluation size are flagged | Connor |
| 2026-12-05 | Gates in `config/thresholds.yaml` confirmed, plus speed, activity and recency. Costs confirmed: $1.50 per micro round turn, 1 tick of slippage per side, scaling with contracts. EV per attempt uses the $99 price | Connor |
| 2026-12-05 | Data: 5 years of 1-minute bars ending 2026-12-01 for MES, M2K, MYM, MCL, MNQ, pre-approved up to $56 in total (fallback: MCL at 3 years). Never past $56 or the credits; nothing bought twice | Connor |
| 2026-12-05 | Split: last 20% of days locked holdout; the rest 50/50 screening then walk-forward validation | Connor |
| 2026-12-05 | Trial budget stays 1,000 across all 5 markets (sizing variants count). The trial count is cumulative across all sessions on this dataset and never reset; the Deflated Sharpe uses the lifetime total (`research/trial_ledger_real.json`) | Connor |
| 2026-12-05 | Choices Claude made during the unattended run are listed in `docs/DECISIONS_NEEDED.md` under "Made during unattended run 2026-12-05". They are Claude's conservative picks, not Connor's decisions, and Connor can overturn any of them | Connor's instruction: take the conservative option, log it, continue |
| 2026-12-06 | Result of the unattended run (not a decision): nothing passed. 171 setup variants on 5 markets, 2 beat random direction, 1 reached validation and lost money out of sample. 323 lifetime trials used; holdout not opened; $52.21 spent on data, $9.07 of credits left. Report: `docs/RESEARCH_REPORT_2026-12-06.md` | Claude's note |
| 2026-12-06 | ROUND 2 of strategy research ordered on the SAME data (5 years; MES, M2K, MYM, MCL, MNQ). No data purchases, no Databento credits. Account stays TradeDay FastPass 50K EOD with the published numbers in the profile | Connor (typed instruction) |
| 2026-12-06 | RULE FIX, supersedes the 2026-12-05 "close only" row: on an End of Day account equity must never fall to the active drawdown floor at ANY point in the day. An intraday dip is a HARD FAIL in the simulator for evaluation and funded (`eod_breach_check: intraday`). The floor still trails only at the close. The "information only" treatment is removed | Connor, from TradeDay's help centre |
| 2026-12-06 | Drawdown lock at the starting balance: still unknown. Both readings reported; headline = strict (the floor keeps trailing) | Connor |
| 2026-12-06 | SPEED GATE changed: the evaluation must be passed in fewer than 40 trading days. Evaluation horizon = 39 trading days; not passed by then = FAIL (was 21). Funded horizon stays 60 trading days | Connor |
| 2026-12-06 | ACTIVITY GATE changed: an average of at least 1 trade per trading day on validation data (replaces trading on 60% of days) | Connor |
| 2026-12-06 | Unchanged for Round 2: sizing (evaluation up to 50 micros; funded 20 micros +10 per $2,000 of EOD profit; per-trade risk $200/$300/$400 including slippage), recency gate, locked 20% holdout, 50/50 screening/validation split, costs, all other gates in `config/thresholds.yaml` | Connor |
| 2026-12-06 | Trial budget for Round 2 = the remaining 677 of the lifetime 1,000 (323 used). Not to be raised. The Deflated Sharpe always uses the lifetime total | Connor |
| 2026-12-06 | Round 1's 171 setups and their failed filter/exit combinations are CLOSED: no retests, no tweaks. Round 2 ideas must be genuinely different strategy types, pre-registered in `research/IDEA_BANK_ROUND2.md` with the trial allocation before any result | Connor |
| 2026-12-06 | Choices Claude made during the Round 2 unattended run are listed in `docs/DECISIONS_NEEDED.md` under "Made during unattended run 2026-12-06". They are Claude's conservative picks, not Connor's decisions | Connor's instruction: take the conservative option, log it, continue |
| 2026-12-06 | Result of Round 2 (not a decision): nothing passed. 21 new setups in 8 families, 201 setup-market tests, 3 beat random direction by 2 standard errors (fewer than chance), 2 advanced, 1 reached validation (MNQ noise-area breakout: profitable out of sample, 28% evaluation pass rate, 4 gates and the stress test failed). 247 trials used, 570 lifetime; holdout not opened; no data bought. Report: `docs/RESEARCH_REPORT_ROUND2_2026-12-06.md` | Claude's note |
| 2026-12-06 | ROUND 3 ordered, unattended, two tracks plus a read-only tools scout. Gates stay as in Round 2 (FastPass 50K EOD, intraday dip = fail, evaluation in fewer than 40 trading days, funded 60 days, recency gate, locked holdout, 50/50 screening/validation, costs). Lifetime trials continue from 570 (430 left, not raised). Round 1 and Round 2 setups that were TESTED and failed stay closed | Connor (typed instruction) |
| 2026-12-06 | ACTIVITY GATE scope changed: "at least 1 trade per trading day on average" now applies to the BOOK (all strategies trading one account), not to each strategy. A component is judged on edge alone; the book is judged on activity, speed and the FastPass simulation | Connor |
| 2026-12-06 | Track A (low-frequency book, existing data, no spending): candidates are (a) Round 1 and 2 setups dropped BEFORE testing only for the activity floor and (b) new selective setups (about 1 to 3 trades a week per market), pre-registered in `research/IDEA_BANK_ROUND3.md` before any result. Up to 250 trials. Component gates on validation data: beats the random baseline, profit after costs out of sample, recency, stress, look-ahead, Deflated Sharpe on lifetime trials, PBO. A book holds only surviving components (at most 6), all on one account. No survivors = no book; never a book from rejects | Connor |
| 2026-12-06 | Track B (order flow): free cost estimates only (`metadata.get_cost`) for trades, tbbo, bbo-1m and mbp-1; ONE pilot sample for at most $8 of the remaining Databento credits; pipeline, tests and a DRAFT idea bank that is not run. No strategy conclusions from the pilot. Live delta must come from NinjaTrader's own tick feed, not Databento. No other spending, no paid or LLM API calls in the research loop | Connor |
| 2026-12-06 | Choices Claude made during the Round 3 unattended run are listed in `docs/DECISIONS_NEEDED.md` under "Made during unattended run (Round 3)". They are Claude's conservative picks, not Connor's decisions | Connor's instruction: take the conservative option, log it, continue |
| 2026-12-06 | Result of Round 3 (not a decision): no book. Track A: 138 pre-registered low-frequency tests, 1 with lift of 2 standard errors (fewer than chance), 1 advanced (MES noise-area breakout, wide band), it failed 4 of 8 component gates on validation data; no component survived, so no book was built. 148 trials used, 718 lifetime, 282 left; holdout not opened. Track B: tick-data prices in `docs/ORDER_FLOW_COSTS.md` (MNQ about $33 to $55 a month, M2K/MYM/MCL $1.50 to $4.30); pilot = 3 months of M2K `tbbo` for $5.39 ($3.68 of credits left); pipeline built and tested; draft idea bank NOT run. Report: `docs/RESEARCH_REPORT_ROUND3_2026-12-06.md` | Claude's note |
| 2026-12-07 | "Exhaust all free strategy options before giving up." Claude's reading (Connor can correct it): one more round (Round 4) on the data already owned, no spending, only ideas never tested before; gates, the lifetime trial budget, the closed setups and the locked holdout are unchanged | Connor (typed instruction) |
| 2026-12-07 | Choices Claude made for Round 4 are listed in `docs/DECISIONS_NEEDED.md` under "Made by Claude in Round 4" (items 88 to 98): 142 trials (140 kept back), free public VIX and Treasury-yield files as signals, timing baselines for long-only rules, two-leg pairs. They are Claude's conservative picks, not Connor's decisions | Claude's note |
| 2026-12-07 | Result of Round 4 (not a decision): nothing passed. 70 pre-registered tests (overnight drift, calendar, daily trend sign, free VIX and yield data, Sunday-reopen gap, two-leg pairs); 1 with lift of 2 standard errors (chance predicts 1 or 2); it (MYM, follow the Sunday gap) failed 6 of 8 component gates on validation data; no book. 80 trials used, 798 lifetime, 202 left; holdout not opened; nothing spent. Claude's judgement: the free strategy options on this data are exhausted. Report: `docs/RESEARCH_REPORT_ROUND4_2026-12-07.md` | Claude's note |
| 2026-12-07 | Research concluded 2026-12-07: no more rounds. `real_data_research_confirmed` set back to false (Claude made the edit on Connor's typed instruction; only Connor reopens it). Wrap-up written: `docs/FINAL_SUMMARY.md` and `docs/PUBLIC_RELEASE_CHECKLIST.md`. Total spend: $58.31 of Databento data, $0 evaluation fees. To resume: order-flow data and the NinjaTrader parity check first | Connor (typed instruction) |

## Safety rules for Claude
- Never place orders. Connor enables strategies himself.
- Never ask for, print, or store credentials in the repo. Use a gitignored `.env`.
- Real money is at risk. Report results honestly, including bad ones: flag overfitting, too few trades, or results that rely on unrealistic fills, even when they look profitable.
