## 8. Everything decided during the run without you

You said: take the more conservative option, log it, continue. These are **my picks, not your decisions**; you can
overturn any of them. The full list with reasons is in `docs/DECISIONS_NEEDED.md` under "Made during unattended run
2026-12-05" (28 numbered items). The ones most likely to matter:

| # | What I picked | Why it matters |
|---|---|---|
| 1 | Intraday dips are not a gate, as you instructed, but every pass rate is shown beside the pass rate "if a dip failed the account" | On 2026-12-01 TradeDay's help centre was recorded as saying an intraday dip below the level fails an End of Day account. If that is right, the second number is the real one |
| 5 | Funded size scaling (+1 contract per $2,000) counts profit left in the account after payouts, and stops at 5 contracts | Neither detail is published; both are the stricter reading |
| 7 | Size = the most contracts whose stop-out (stop + exit slippage + commission) fits the risk cap; a trade is skipped if one contract already costs more | This is how "per-trade max risk, slippage included" was turned into code |
| 8 | "Only works at evaluation size" = loses money at the funded limit, or more than 25% of funded trades are cut by the limit and fewer than half of funded accounts reach a payout | My definition of your flag |
| 11 to 13 | Activity = share of days with a trade at the traded size; recency = last 252 validation days; profit gate at 1 contract and at the traded size | How your new gates were measured |
| 14, 15 | Filters and exits are ranked at $300 risk; Stage C tests $200 / $300 / $400 with daily profit cap none / $900 / $1,350, daily loss stop none / $600, payout reserve $0 / $1,000 | The grid is mine; you gave the risk levels |
| 16, 17 | Trades-per-day caps raised to 3 on the continuous-signal setups; four variants dropped by reasoning because they cannot trade on 60% of days | Changes to the menu, made before any real-data result |
| 18 | Outside breadth data excluded; a breadth proxy from our own four index micros used instead | The only free breadth history found is marked not point-in-time by its own source |
| 19 | Six ideas from the alpha library added, ten deferred to a next session | To stay inside the 1,000-trial budget |
| 20 | Stage D removes filters that do not earn their place; exit features and daily risk rules are tested and reported but not swapped | The walk-forward is built on the chosen exit |
| 23 | Bought all five markets at 5 years for $52.21 | Under your $56 pre-approval; the MCL fallback was not needed |
| 24, 25 | Bad-day rules: half days, holes over 30 minutes and bad ticks are excluded. 2025-04-07 was excluded on three markets by the bad-tick rule although it was a real news whipsaw | One day; I applied the rule as written rather than adjust it by hand |
| 26 | Data checks ran on research days only. The roll-adjusted series was built over the whole file, and one summary line I printed (bar count, last date, lowest adjusted price per market) covered the whole file | No strategy, signal or return was computed on holdout bars |
| 27 | Fixed a roll bug found on the 5-year files and rebuilt the series from the stored contracts | The series had stopped rolling after the December 2025 contract. No new download |
| 28 | Repaired the spend ledger after I ran a `git stash` while the download was still writing it | My mistake. Rebuilt from both copies and checked; please compare with the portal |

## 9. Housekeeping for you

1. **Rotate the old Tradovate API secret.** It is in the git history of the old bot at `reference/NinjaKing` (found
   on 2026-12-01; names only are in `docs/PRIOR_BOT_REVIEW.md`). Rotate it in Tradovate; the old repo's history
   cannot be trusted to stay private. I did not touch it.
2. **Fix line 1 of `.env`.** I checked the shape only, not the values: line 1 is an 18-character line of text with
   spaces and no `=` sign, so it is not a `NAME=value` line. That is what makes every run print "python-dotenv could
   not parse statement starting at line 1". Put a `#` in front of it or delete it. Lines 2 to 4 are fine
   (`DATABENTO_API_KEY` is set; the two Telegram values are empty).
3. **Compare the spend ledger with the Databento portal.** The ledger says $52.92 spent in total ($0.71 before this
   run, $52.21 in it) and $9.07 of the $61.99 credits left. These are Databento's own estimates taken just before
   each download, so the portal is the final word. Two reasons to check: the hung request from 2026-12-02 (about
   $0.015, never recorded), and the ledger repair in item 28 above. The credits expire about 2027-01-13.
4. **Back PropKilla up to a PRIVATE GitHub repo.** I did not push anything or create anything. Checked first:
   - `.env`, `data/store/` and `reference/` are gitignored (confirmed with `git check-ignore`), and none of them is
     tracked. `reference/README.md` and `.env.example` (empty values) are tracked on purpose.
   - No path that should be private was ever committed (108 distinct paths in the whole history).
   - A scan of the whole history for key-shaped strings (Databento keys, tokens, passwords, private keys) found none.
   - There is no git remote configured yet.

   Steps:
   1. On github.com: New repository, name `PropKilla`, **Private**, and do not add a README, licence or
      `.gitignore` (the repo already has them).
   2. In the project folder: `git remote add origin https://github.com/<your-username>/PropKilla.git`
   3. `git push -u origin main`
   4. On the repo page, check that it says Private and that there is no `.env`, no `data/store` and no
      `reference/` folder beyond its README.
   5. Later backups: `git push`.

   The bought market data (`data/store/`, about 60 MB per market) is **not** in git and so is not backed up by
   this. It cost $52.92 and the ledger refuses to buy a range twice, so copy that folder somewhere safe as well.

## 10. Recommended next steps

**Holdout test: no finalist qualifies.** Nothing met the gates, so there is nothing to test on the holdout. I
recommend keeping it locked. That is your decision.

**Do not buy an evaluation on the strength of this run.** The honest reading of the evidence:

- **The simple intraday setups in this menu show no edge on these five micros after costs.** Of 171 variants, 43
  made money before costs and 23 after costs on screening data, and only 2 beat random direction by 2 standard
  errors. Chance alone would give about 4.
- **Your speed rule is very demanding at these risk levels.** $3,000 in 21 trading days at $200 to $400 of risk per
  trade needs roughly 8 to 15 units of risk in net profit in a month. The matched zero-edge baseline passes about
  22% of the time in 21 days; the one finalist passed 24%, and 28% with 120 days. More time did not rescue it.
- **Under the strict drawdown reading, the funded stage is the harder half.** With the floor trailing forever and
  payouts shrinking the cushion, a strategy with no real edge at $400 risk per trade blew every funded account
  within 60 days. Whether the floor locks at the starting balance matters a great deal for funded value, and it is
  still unpublished.

Options, for you to choose from (my recommendation first):

1. **Ask TradeDay two questions before spending more research time** (recommended, costs nothing): does an
   intraday dip below the floor fail an End of Day account, and does the funded floor stop trailing at the starting
   balance? Both change the funded value of any strategy by a lot. In this run 77% of the finalist's evaluation
   attempts dipped to the floor intraday at least once.
2. **Run the deferred ideas and a different family of ideas with the 677 trials left.** The deferred list is in
   section 4. Ideas this menu did not cover: longer holds (overnight or multi-day, if a plan allows them),
   event-day rules (FOMC, CPI, month-end), cross-market signals between the index micros, and volatility-scaled
   position sizing. Every new trial adds to the lifetime count of 323, which raises the bar the Deflated Sharpe sets.
3. **Reconsider the speed gate.** A 21-day limit at $200 to $400 of risk rewards variance more than edge. If you
   would accept 40 to 60 trading days, lower-variance strategies become viable. Note that this would not have
   changed this run's result.
4. **Stop here and keep the money.** $9.07 of data credits are left and no evaluation fee has been spent.

Nothing in this run needs an urgent decision. The items that do need you are in section 9.
