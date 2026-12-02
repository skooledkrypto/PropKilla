# DECISIONS NEEDED

Nothing below has been decided. Every item is a config value with a labelled placeholder so the code can run.
Changing a placeholder never needs a code change. When Connor decides, record it in the Decisions log in `CLAUDE.md`.

The research report on real data is the main evidence for D1 to D5. It does not exist yet: the only run so far
used synthetic data, which has no edge by construction and says nothing about any market or strategy.

## Strategy and market

### D1. Markets / instruments
- **Where:** `config/research.yaml` → `markets`; specs in `config/instruments.yaml`.
- **Options:** MNQ, MES, MYM, M2K, MGC, MCL (all six run by default), or others added to `instruments.yaml`.
- **Trade-offs:** more markets = more chances for one to look good by luck (the trial count rises, the Deflated
  Sharpe gets stricter). Tick value sets how finely risk can be sized against a $1,000 drawdown: one MNQ tick is
  $0.50, one MCL tick is $1.00, one MES tick is $1.25.
- **Settles it:** the ranked report on real data, compared against the zero-edge columns; plus which markets the
  chosen firm permits.

### D2. Strategy type
- **Where:** `config/strategies.yaml` (`enabled`, `params`, `grid`).
- **Options built as test subjects:** opening range breakout, VWAP reversion, trend with regime filter. Others can
  be added by writing one class in `research/strategies/`.
- **Trade-offs:** none of the three is a recommendation and none was tuned. Each added strategy or grid value
  raises the trial count.
- **Settles it:** out-of-sample trades ≥ threshold, Deflated Sharpe, PBO, sensitivity plateau, and pass rate well
  above the matched zero-edge baseline.

### D3. Timeframe, session, entry window
- **Where:** `config/research.yaml` → `data.bar_minutes`, `engine.flatten_time`; `config/instruments.yaml` →
  `rth_start` / `rth_end`; each strategy's `entry_start` / `entry_end`.
- **Options:** 1-minute bars (default, most accurate fills) or coarser; RTH only or including overnight.
- **Trade-offs:** the fill model is conservative, and the bias grows with bar size (a 5-minute bar touches both
  stop and target more often, and the stop always wins). Coarser bars therefore understate results.
- **Settles it:** research on real data at 1 minute; parity check against NinjaTrader on the chosen bar size.

### D4. Parameter grids and how much to search
- **Where:** `config/strategies.yaml` → `grid`.
- **Trade-offs:** a wider search finds better-looking results and makes each one less believable. Every variant
  is counted in `research/variant_ledger.json` and feeds the Deflated Sharpe.
- **Settles it:** Connor's call on search budget before looking at results, not after.

### D5. Position size (contracts per trade)
- **Where:** each strategy's `qty` in `config/strategies.yaml`.
- **Trade-offs:** this is the main lever on pass rate AND blow rate. Too small and an evaluation times out (on
  synthetic data the 1-contract random baseline almost never reached the target in 60 days); too large and one
  bad day ends the account. It interacts with D8 (contract limit) and D9 (drawdown type).
- **Settles it:** the prop simulator's pass / blow / timeout split at several sizes, per firm profile.

## Firm

### D6. Prop firm
- **Where:** `config/firms/*.yaml`; `config/research.yaml` → `firms`.
- **Options:** TradeDay (25K intraday and EOD profiles built from the plan page), MFFU, FundedNext Futures,
  Tradeify (templates with UNVERIFIED numbers). Topstep is ruled out.
- **Trade-offs:** see hard constraints in `CLAUDE.md`. Tradeify needs a sole-ownership proof and forbids using
  the bot elsewhere. TradeDay gives no API access and bans third-party bots (ours is self-built).
- **Already settled (2026-12-01):** TradeDay has confirmed local automation (Connor's previous account).
- **Deferred (Connor, 2026-12-01):** fees, payouts and why the earlier MFFU and TradeDay accounts ended. These
  wait until a strategy passes the research gates. No firm spending before then.
- **Settles it:** research results; then the simulator's EV per firm once fees are verified.

### D7. Plan, account size, drawdown type
- **Where:** one YAML per plan in `config/firms/`.
- **Options:** e.g. TradeDay 25K Intraday vs End of Day; larger sizes need new YAML files.
- **Trade-offs:** intraday trailing drawdown trails open profit, so a trade that runs up and comes back can fail
  the account while closing green. EOD trailing only moves on the closing balance. EOD plans usually cost more.
- **Settles it:** the strategy's intra-trade excursions (MAE, intra-trade swing) from research, run through both
  profiles side by side. The report already does this.

### D8. Unverified firm values
**Four TradeDay rules are no longer blocking (Connor, 2026-12-01).** They are config options under
`unknown_rules` in `config/firms/tradeday_25k_*.yaml`, each with a strict and a generous value. The simulator
runs both, the report shows them side by side, gates are judged on the strict reading, and a strategy that
only passes under the generous reading is flagged.
| Rule | Strict | Generous |
|---|---|---|
| Contract limit unit | 2 micros | 2 minis (20 micros) |
| Drawdown lock at starting balance | floor keeps trailing | floor stops at the starting balance |
| Intraday dip below the EOD floor (EOD plan) | fails the account | only the close counts |
| Flat-by time | 15:10 CT (placeholder) | 15:50 CT (placeholder) |

The two flat-by times are placeholders for Connor to set. Flat-by changes the backtest's trades, so it is not
re-simulated: with the engine flattening at 15:00 both readings give the same result. If
`engine.flatten_time` is ever set later than the strict time, those rows fail a flat-by gate under the strict
reading and are flagged.

Everything else marked `UNVERIFIED` in the firm YAMLs is **deferred until a strategy passes the gates**:
| Value | Why it matters |
|---|---|
| TradeDay contract limit unit (2 minis or 2 micros) | A factor of 10 in allowed size. Code reads `unconfirmed` the strict way (2 micros). |
| Does the trailing floor lock at the start balance? | Changes how much room a profitable account has. |
| EOD plans: is the floor enforced intraday or only at the close? (`eod_breach_check`) | Decides whether an intraday dip fails the account. |
| Daily loss limit (none shown for TradeDay) | Extra way to fail. |
| Evaluation fee, billing period, reset fee, activation fee | Drives cost per pass and EV. All current values are guesses. |
| Funded rules: drawdown, payout buffer, minimum days, split, payout frequency, caps | Drives the funded half of EV. All guesses. |
| Flatten-by time | Engine `flatten_time` must be at or before it. |
| MFFU / FundedNext / Tradeify: every number | Templates only. |

## Costs and thresholds

### D9. Cost assumptions
- **Where:** `config/costs.yaml`.
- **Placeholders (the proposals in `CLAUDE.md`):** $1.50 per micro round turn, 1 tick slippage per side, limits
  need 1 tick of trade-through, 0 ticks slippage on targets.
- **Settles it:** the firm's real commission schedule; then the journal's live-vs-backtest report, which measures
  real slippage in ticks.

### D10. Pass/fail thresholds for a strategy
- **Where:** `config/thresholds.yaml`.
- **Placeholders:** ≥ 200 OOS trades, OOS profit after costs, MC pass rate ≥ 60%, pass rate ≥ 20 points above the
  matched zero-edge baseline, Deflated Sharpe ≥ 0.95, PBO ≤ 0.50, EV > 0.
- **Trade-offs:** looser gates let luck through; stricter gates may reject everything. The report shows which
  gate each row fails, so the cost of each gate is visible.

### D11. Budget cap
- **Where:** `config/thresholds.yaml` → `budget_cap_usd` (currently `null`; nothing enforces it yet).
- **Settles it:** Connor. Compare with the report's "cost per pass" and its confidence interval.

### D12. Validation settings
- **Where:** `config/research.yaml` → `validation`.
- **Placeholders:** 20% holdout, walk-forward 60 days train / 20 days test, selection by Sharpe.
- **Trade-offs:** longer training windows are steadier and leave fewer OOS trades. The holdout can only be used
  once honestly; `--unlock-holdout` logs every use.

### D13. Prop simulator settings
- **Where:** `config/research.yaml` → `prop_sim`.
- **Placeholders:** 1,000 simulations, 60 trading days per evaluation attempt, 60 days funded horizon, single-day
  resampling (`block_days: 1`).
- **Trade-offs:** the horizon decides what counts as a timeout and how many monthly fees an attempt costs.
  `block_days > 1` keeps losing streaks together and is more pessimistic.

## Live bot

### D14. Kill-switch settings (bot's own limits)
- **Where (research):** `config/research.yaml` → `prop_sim.overlay`. **Where (live):** strategy properties in
  NinjaTrader, group "PropKilla 2 - Kill switch".
- **Options:** daily profit cap (proposal: 25% of target, to stay under a 30% consistency rule), own daily loss
  stop, drawdown buffer, max trades per day, entry cutoff.
- **Trade-offs:** a profit cap protects the consistency rule and slows the evaluation. A larger drawdown buffer
  stops earlier and wastes usable room. Set the same values in research and live, or the simulation is of a
  different bot.

### D15. Live platform and connection
- **Options:** NinjaScript in NinjaTrader 8 (built here; NinjaTrader 8.1.8.1 is already installed on this PC),
  on a Tradovate or Rithmic connection, or another firm-supported platform (would need a rewrite).
- **Settles it:** the chosen firm's supported platforms and whether its connection passes the sim checklist in
  `live/ninjascript/README.md`.

### D16. Reconciler settings
- **Where:** strategy properties, group "PropKilla 3 - Reconciler".
- **Placeholders:** 2 s grace for transient mismatches, 10 s in-flight timeout, 5 s exit timeout before
  `Account.Flatten`, account-position check on.
- **Trade-offs:** a short grace period risks false incidents on a slow connection (each one flattens and disables
  the bot); a long one leaves a real fault unprotected for longer. Tune from the sim run on the firm's connection.

### D17. News handling
- **Where:** strategy properties, group "PropKilla 4"; calendar CSV maintained by Connor.
- **Options:** block entries only, or also flatten inside windows; fail closed when the calendar is stale, or not.
- **Trade-offs:** there is no automatic calendar source (a web feed would be a second moving part). A stale
  calendar with fail-closed on means no trades; with it off, news is silently ignored.
- **Settles it:** the chosen firm's news rules for evaluation and funded accounts.

### D18. Second safety layer (Risk Guardian AddOn)
- **Options:** run it beside the bot's own kill switch, or not.
- **Settles it:** its licence, and whether the chosen firm allows it (see `CLAUDE.md`).

### D19. Research tooling
- **Built:** Python + Databento loader + own event-driven backtester.
- **Alternatives not built:** NautilusTrader (LGPL), vectorbt (Commons Clause licence) for faster screening.
- **Settles it:** Connor, after seeing whether the current runner is fast and trustworthy enough (a full
  6-market synthetic run takes about a minute).

### D20. Roll handling for continuous contracts
- **Where:** `config/research.yaml` → `data.roll`.
- **Options:** roll on volume crossover or N days before expiry; back-adjust by difference, ratio, or not at all.
- **Trade-offs:** difference adjustment keeps point P&L right and distorts percentage moves on long histories;
  no adjustment leaves fake gaps at rolls that a strategy can "trade".

### D21. Sim-account gate before buying an evaluation
- **Proposal in `CLAUDE.md`:** a sim run with zero reconciler incidents first. Length of that run is not set.
