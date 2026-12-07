# KNOWN ISSUES

Nothing here failed a test. These are limits, assumptions and unverified parts that could cost money if ignored.
Ordered by how much they matter.

## Not yet verified against the real thing

1. **The NinjaScript strategy base has never run inside NinjaTrader.** The three files in
   `live/ninjascript/Strategies/` compile against the installed NinjaTrader 8.1 assemblies, and the logic they
   call is unit-tested, but no order has been placed in sim or live. Event ordering, order-state transitions and
   `Account` values are assumptions until the sim checklist in `live/ninjascript/README.md` is done.
2. **Databento loader has run against the real API once** (M2K, November 2026, $0.12; 22 trading days, 390
   regular-session bars on every full day). That run exposed a roll bug, now fixed and tested: the last days of
   any download were switched to the thin back-month contract. Rolls across a real quarterly expiry and on
   gold's serial months are still only tested on synthetic data; check the roll list after the first
   multi-year download. Databento does not return the charged amount per request, so `docs/DATA_SPEND.md`
   records the estimate taken just before each download; compare it with the portal balance.
3. **NinjaTrader export column names are taken from documentation, not a real file.** If
   `journal/nt_import.py` cannot find a column it stops and lists the headers it saw; add the name to `ALIASES`.
4. **Firm rules and fees are mostly unverified.** TradeDay target, drawdown, contract limit, consistency and
   minimum days come from the plan page. Every fee, every funded-stage rule and every number in the MFFU,
   FundedNext and Tradeify templates is a placeholder. EV and cost-per-pass figures mean nothing until these
   are replaced (see `DECISIONS_NEEDED.md` D8).
4a. **Unconfirmed TradeDay rules are simulated under two readings, not resolved.** Headline numbers use the
    strict reading. The flat-by time is the exception: it is not re-simulated, only checked against the
    engine's flatten time, and its two candidate times are placeholders. The live kill switch does not read
    `unknown_rules`; its NinjaTrader properties must be set by hand (use the strict values until confirmed).
4b. **After the target is reached, the simulated bot keeps trading at full size** on the remaining required
    trading days (TradeDay needs 5). A real bot could trade smaller on those days; that choice is not modelled.
5. **Kill-switch equity source.** Live, the kill switch reads account cash value plus account unrealized P&L.
   Whether those match the firm's own drawdown calculation (commissions, timing, tick-level peaks) has to be
   checked on the firm's connection. A firm that marks the peak on every tick can see a higher peak than
   NinjaTrader reports. The drawdown buffer is the protection against that gap.
6. **Attaching to an account that is already in progress.** The floor is computed from the start balance unless
   a saved state file exists. For an evaluation already under way, enter the firm's current floor in
   "Current floor from firm dashboard" or the bot will think it has more room than it does.

## Modelling limits (research side)

7. **Intra-trade risk uses three summary numbers per trade** (MAE, MFE, worst peak-to-trough swing), not the
   tick path. Inside a bar the favorable extreme is assumed to come first. This overstates trailing-drawdown
   breaches, more so on coarse bars.
8. **The fill model is conservative by design** and biased against the strategy: stop wins ties, limits need a
   trade-through, gaps fill at the open, targets never fill better than the limit. On synthetic data a
   zero-edge random strategy shows a small negative gross expectancy on 5-minute bars (about -$3.8 per trade on
   MNQ) and about -$1.5 on 1-minute bars (not statistically different from zero). Use 1-minute bars for decisions.
9. **Fills are still not real fills.** No queue position, no partial fills, no order-book depth. One tick of
   slippage is a placeholder. Strategies with tight brackets are the most exposed (and are what firms flag as
   exploiting simulated fills).
10. **Monte Carlo resamples days as if independent.** Losing streaks and volatility regimes are broken up, so
    blow rates can be understated. `prop_sim.block_days` > 1 keeps runs of days together.
11. **Funded-stage simulation is generic.** One payout policy shape (buffer, minimum, frequency, split). The
    floor does not move after a payout. Real firms differ, and all funded values are unverified.
12. **Consistency rule is modelled as "best day ≤ X% of total profit".** Firms word it differently. Live, only
    the daily profit cap protects it; minimum trading days and consistency are not tracked by the live bot.
13. **The random-entry baseline depends on its own sizing.** With 1 micro and a 60-tick bracket it almost never
    reaches a target in 60 days (mostly timeouts), so its pass rate reads near 0%. The published 17 to 26%
    zero-edge figures use much larger risk per trade. The MATCHED baseline (the strategy's own trades with
    direction flipped) is the fair comparison and is what the gates use.
14. **Walk-forward uses a shortcut** (each variant is backtested once and sliced by day). It is exact only
    because positions are never held overnight; `hold_overnight: true` is refused by the walk-forward.
15. **One position at a time, one market per strategy instance.** No portfolio simulation across markets on one
    account (shared drawdown, shared contract limit).
16. **Deflated Sharpe trial count** is every distinct variant ever run on that data source. It cannot count
    ideas tried and discarded outside this code.
17. **CME calendar is rule-based.** Holiday full and early closes are computed, not downloaded. Irregular
    sessions (for example a Good Friday that trades part of the day) are not modelled. Real data wins: the
    backtest uses whatever bars exist.
18. **Roll handling:** ratio back-adjustment moves prices off the tick grid; difference adjustment can make old
    prices negative for some markets. Rolls were tested on synthetic contracts and one real month with no roll
    in it.
19. **Parity timestamps.** Python stamps fills at the bar open, NinjaTrader's Strategy Analyzer at the bar close.
    The parity checker tolerates and reports the constant offset; a real mismatch inside one bar can hide in it.

## Live-side limits

20. **A rejected or missing entry still counts toward max trades per day** (counted at submit).
21. **Telegram from NinjaTrader** reads Windows environment variables, sends on a background thread and drops
    messages silently if Telegram is unreachable (they are still in the log file).
22. **No automatic news calendar.** The CSV is maintained by hand. The sample file contains example rows only.
23. **Time zones.** Exchange time is derived from NinjaTrader's configured time zone and Windows' "Central
    Standard Time" zone. A wrong NinjaTrader time-zone setting shifts the flatten time.
24. **`IsExitOnSessionCloseStrategy` is off** so NinjaTrader does not create orders the reconciler does not know.
    The bot's own flatten time is the only end-of-day exit.
25. **No .NET SDK on this PC.** C# tests are compiled with the .NET Framework compiler that ships with Windows;
    the NinjaScript compile check uses the Roslyn compiler from Visual Studio Build Tools, which happens to be
    installed. On a PC without it, that check is skipped and compiling happens inside NinjaTrader.

## Housekeeping

26. Git prints "LF will be replaced by CRLF" warnings on Windows. Harmless.
27. `research/variant_ledger.json` currently holds 162 synthetic variants from the plumbing runs. They are keyed
    under `synthetic/` and do not count against real-data research.

## Added in the overnight run (2026-12-02)

- **TradeDay's official pages contradict each other** for FastPass 50K: minimum trading days (3, none, or 7),
  funded drawdown ($2,000 on the plan card, $1,500 in one worked example), one-time fee versus "next subscription
  payment". `config/firms/tradeday_fastpass_50k_eod.yaml` uses the stricter value and simulates three rules under
  both readings (drawdown lock, minimum days, payout consistency basis).
- **Tier-1 news liquidation is not modelled.** TradeDay closes positions 2 minutes before tier-1 releases and
  allows re-entry 2 minutes after. The backtest holds through them.
- **Not found on official pages:** commissions, payout frequency, what the drawdown does after a payout (modelled
  strictly: the floor does not move down), any daily loss limit. The funded scaling rule (+1 contract per $2,000
  of profit) is not modelled.
- **The Deflated Sharpe gate is applied to out-of-sample returns with the full trial count.** That is strict. On
  the planted-edge synthetic run it rejected strategies with very high out-of-sample Sharpe. The gate is unchanged.
- **Simulator horizons (120 trading days each for the evaluation and the funded stage) are Claude's settings** in
  `config/overnight.yaml`, not Connor's. Expected payout only counts payouts inside the funded horizon.
- **Partial exits are not testable** (one position, one exit per trade).
- **Feasibility screen:** days are 24-hour UTC windows, commissions are placeholders, and QG was not screened
  (its download hung twice; the hung request may have cost about $0.015 without being recorded in the ledger).
- **The old runner (`research/runner.py`) with `firms: all` now also loads the FastPass profile.**

## Added in the unattended run (2026-12-05)

- **Intraday dips are not a gate (Connor's instruction), but TradeDay's help centre was recorded on 2026-12-01 as
  saying an intraday dip below the level fails an End of Day account.** If the help centre is right, the true pass
  rate is the "if a dip failed the account" column, not the headline.
- **The Deflated Sharpe benchmark depends on the spread of Sharpe ratios across all trials.** On synthetic data
  with a planted edge that every trend setup shares, that spread is large and the gate rejects everything (seen
  again on 2026-12-05: six finalists with 94 to 100% pass rates, Deflated Sharpe 0.00). On real data the spread is
  expected to be far smaller. The gate is unchanged.
- **Daily-level filters cut days by design** (for example a volatility regime is true on about half of all days),
  so most of them cannot pass the 60% activity floor. That is the floor working as Connor set it, not a bug.
- **Five-minute features are built from 1-minute bars by counting bars back**, so a missing minute shifts the
  window by a minute. This matters only in thin periods.
- **The `distribution` filter uses percentage changes of back-adjusted prices**, which are slightly off for older
  dates (the adjustment shifts price levels by the sum of later roll gaps).
- **Funded Live (90/10 split) is not modelled**; the funded stage is Funded Sim at 80/20 for 60 trading days.

## Added in the Round 2 unattended run (2026-12-06)

- **Intraday equity is only seen at 1-minute resolution.** The hard-fail rule for a dip to the drawdown floor uses
  each trade's worst point on 1-minute bars plus one tick of stop slippage. A faster spike through the stop would
  be worse than modelled.
- **`huggingface_hub` could not download the Kronos weights on this PC** (`RecursionError` inside `truststore`
  during the TLS setup). Worked around by downloading the four public weight files with `curl` into
  `data/store/kronos_weights/` and loading them from disk. Nothing was skipped.
- **Kronos forecasts are sampled, not deterministic by nature.** Each batch is seeded from its first checkpoint, so
  a rerun with the same batching gives the same numbers; a different batch size would not.
- **Kronos was pre-trained on public market data that may include the screening period.** A screening result from
  it is weaker evidence than the same result from a rule.
- **Sessions family: overnight fills are costed like daytime fills** (1 tick per side). Thin-hours slippage on M2K,
  MYM and MCL is probably worse.
- **Session clock times are fixed in Chicago time.** In the weeks when Europe and the US are on different
  daylight-saving time the London open is an hour off.
- **Cross-market setups use the other markets' bars with the same timestamp**, forward-filled for up to 3 minutes
  when a market did not trade. Live, the bars of four instruments do not close at exactly the same instant; the
  1-bar-delay stress test is the check for that.
- **EIA release times before 2026 could not be verified**, so the event filter blocks the whole day.
- **The ML walk-forward retrains every 60 trading days** with fixed settings. No hyper-parameter search was done
  beyond the 8 registered configurations, so better settings may exist; searching for them would cost trials.
- **Trial caps allow one full run per family (two for cross-market and ML).** A second survivor in a family is
  reported as "passed Stage A, not started" and is not tested further in this round.


## Added in the Round 3 unattended run (2026-12-06)

- **A book's overlapping trades are merged with their worst excursions added.** The simulator has no per-minute
  equity path for each trade, so trades open at the same time are treated as if all were at their worst point
  together. This overstates the drawdown risk of a book. No book was built in Round 3, so no result depends on it.
- **The Deflated Sharpe bar is very high and partly a cost artefact.** The benchmark is the best Sharpe expected
  from 718 no-skill trials, scaled by the spread of trial Sharpes. That spread (0.079 per day) is wide because many
  high-frequency trials lose heavily to costs. The resulting bar is a daily Sharpe of 0.25 (about 4.0 a year). With
  the textbook no-skill spread it would be about 0.14 a day (2.3 a year). The gate was not changed; the alternative
  is reported as an information column. Which spread to use is Connor's decision (report, section 6).
- **Long-only ideas cannot be tested by the Time Machine baseline.** Random direction with the same share of longs
  is identical to a long-only rule, so the lift is always zero. The turn-of-the-month idea was dropped for this
  reason. A second baseline (same trade on all other days) would be needed.
- **Low-frequency components have few trades.** Fourteen of the 138 Stage A tests had fewer than 80 screening
  trades and could not be judged at all.
- **EIA setup:** standard Wednesdays only, release time assumed 09:30 CT; 39 holiday-moved weeks left out.
- **Order-flow pilot is one market for three months** (M2K, 2025-08-01 to 2025-10-31). MNQ, the market Connor
  named, costs about $41 a month for `tbbo`, over the $8 cap. Frequencies measured on M2K may not carry to other
  markets.
- **Databento marked 2025-09-17 and 2025-09-24 as degraded quality** in the pilot. They were kept; the pilot draws
  no conclusions.
- **Tick volume and bar volume disagree on one pilot day (2025-09-16)** and on 1.5% of bars: the bars roll on our
  own volume rule, the ticks on Databento's `v.0` rule (the previous day's volume), one day apart at the September
  roll. A real order-flow round should build bars and ticks from the same contract series.
- **Top-of-book features are sampled only at trade times** (`tbbo` gives the quote just before each trade), not
  continuously. `mbp-1` would fix that at 2 to 4 times the cost.
- **M2K top of book is thin:** median 3 contracts at the best bid or ask at trade times, mean spread 1.2 ticks.
  The cost model (1 tick of slippage per side at any size) is optimistic for orders of 10 or more M2K contracts.
  The same check has not been done for the other markets (no tick data).
- **"Same exchange timestamp and side = one aggressor order"** is a heuristic for large-trade detection; Databento
  documents it in an equities example, not for CME.
- **NinjaTrader order-flow features have not been built or run.** The feasibility note is from documentation. Trade
  counts, large-trade grouping and book sizes may differ from the research numbers; a parity check is required.
- **Sub-agent research:** `docs/TOOLS_SCOUT.md` and the Round 3 section of `docs/REFERENCE_NOTES.md` were drafted
  by research sub-agents from public pages. Their own "not verified" lists stand.
- **python-dotenv warns "could not parse statement starting at line 1"** on every Databento call: line 1 of `.env`
  is still a text line with no `=` (Round 1 housekeeping, Connor). The key is read correctly.
- **A shell quoting mistake during this run** made the shell try to run a few backticked words from a text block as
  commands (all failed with "command not found"; two Markdown files were opened as scripts and stopped at their
  first lines). Nothing was changed or sent anywhere; the damaged text was rewritten. Long text is now written
  with the file tools only.

## Added in Round 4 (2026-12-07)

- **FRED timed out** (two attempts, 30 and 90 seconds) when the 10-year yield was requested. The Treasury's own yearly files were used instead (`data/external.py`). Skipped, not retried.
- **Two-leg pairs are approximations.** Stops are checked at bar opens and closes and filled at the stop level; the "+$1 commission" stress adds $1 per pair unit, not per contract; the book (Stage K) cannot hold a pair and stops with an error if one ever survives. None of this mattered in Round 4: every pair lost before costs.
- **Overnight and Sunday-evening trades use the daytime 1-tick slippage.** Optimistic. Relevant to the Sunday-gap near-miss, which failed anyway.
- **The outside daily files are not versioned.** They were downloaded on 2026-12-07 into `data/store/external/` (gitignored). A later download can differ if the source revises a value.

