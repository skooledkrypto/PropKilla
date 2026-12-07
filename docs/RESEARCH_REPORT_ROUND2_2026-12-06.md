# Research report, Round 2 (2026-12-06)

## 1. Summary

**Nothing passed.** No strategy met the gates, so there is no finalist and nothing qualifies for a holdout test.

- 21 new setups in 8 idea families were pre-registered and run on screening data: 201 setup-and-market tests (24 more were dropped unrun because their signals could not give 1 trade a day).
- Only 3 of the 201 beat a random-direction baseline by 2 standard errors. Chance alone would give about 5, so Stage A shows no evidence of an edge in any family.
- 2 advanced: the noise-area breakout on MNQ and one machine-learning configuration on MES. The ML model lost money after costs with every filter and stopped at Stage B.
- The noise-area breakout on MNQ reached validation. It made money out of sample ($5,458 at 1 contract over 498 days) but passed only **28%** of simulated 39-day evaluations (gate: 60%), and failed 4 gates and the stress test. It is a near-miss, not a winner.
- Trials: 247 used in Round 2, **570 lifetime** of 1,000. The holdout was never loaded. No data was bought and no Databento credits were spent.

## 2. Rule fix and the gates used

**Confirmed: an intraday dip to the drawdown floor is now a hard fail** in the simulator, for the evaluation and the funded stage (`eod_breach_check: intraday` in `config/firms/tradeday_fastpass_50k_eod.yaml`). The floor still moves only at the close. The "information only" treatment is gone, and the generous reading no longer relaxes this rule. The simulator tests were re-run: a trade that dips $2,500 and closes +$100 now fails the account in both stages; a dip that stops $1 above the floor survives. 185 tests pass.

| Gate | Value used in this round |
|---|---|
| Account | TradeDay FastPass 50K EOD: $3,000 target, $2,000 end-of-day trailing drawdown, 45% consistency, 3 minimum days, 50 micros; funded: 20 micros +10 per $2,000 of profit, 5 profitable days of $150+ per payout, $250 to $1,500 per payout, 80/20 split |
| Intraday dip to the drawdown floor | **Hard fail**, evaluation and funded (the floor still trails only at the close) |
| Drawdown lock at the starting balance | Unknown: both readings reported; headline = strict (keeps trailing) |
| Speed gate | 60% or more of simulated evaluations pass within 39 trading days; later = fail |
| Activity gate | 1 trade per trading day or more on average, validation data |
| Recency gate | profit after costs on the last 12 months of validation data |
| Out-of-sample trades | 200 or more, with profit after costs |
| Edge over the matched zero-edge baseline | pass rate 20% points higher, same horizons |
| Deflated Sharpe | 0.95 or more, with the lifetime trial count (570) |
| PBO | 0.5 or less |
| EV per attempt | positive at the $99 price |
| Funded stage | 60 trading days, funded size limits |
| Costs | $1.50 per micro round turn, 1 tick of slippage per side |
| Sizing | per-trade risk $200 / $300 / $400 including slippage; up to 50 micros in the evaluation |
| Data | first 40% of days screening, next 40% validation, last 20% holdout (locked, never loaded) |

## 3. Idea bank

Pre-registered in `research/IDEA_BANK_ROUND2.md` (commit `a75c79d`) before any Round 2 result.

| Family | Source | Setups | Trials allocated | Trials used (A / B / C / D) | Total used |
|---|---|---|---|---|---|
| 1. Cross-market | lead-lag and pairs literature; claude-trading-skills pair-trade-screener; vectorbt PairsTrading | `x_catchup`, `x_leader`, `x_spread_rev`, `x_div_fade`, `x_conf_break` | 142 | 37 / 0 / 0 / 0 | 37 |
| 2. Cross-sectional ranking | Vibe-Trading alpha library (alpha101 #2, #33, #34, #38) | `xs_mom`, `xs_rev`, `xs_voladj`, `xs_a38`, `xs_a34`, `xs_a2` | 90 | 41 / 0 / 0 / 0 | 41 |
| 3. Sessions | session-range practice (Connor's list) | `asia_break`, `asia_fade`, `handoff_mom`, `handoff_rev` | 85 | 40 / 0 / 0 / 0 | 40 |
| 4. Scheduled events | Fed, BLS and EIA official calendars | filter `event:avoid` only | 0 | 0 / 0 / 0 / 0 | 0 |
| 5. Intraday momentum | Zarattini, Aziz and Barbon (2024) | `noise_break` | 55 | 5 / 8 / 28 / 2 | 43 |
| 6. Regime switching | claude-trading-skills (market-environment-analysis, crypto-regime-analyzer) | `rs_intra`, `rs_daily` | 65 | 20 / 0 / 0 / 0 | 20 |
| 8. Machine learning | scikit-learn gradient boosting (own design) | `ml` | 130 | 40 / 8 / 0 / 0 | 48 |
| 9. Kronos | reference/Kronos (Kronos-mini) | `kronos` | 30 | 8 / 0 / 0 / 0 | 8 |
| 10. Other documented effects | Heston, Korajczyk and Sadka (2010) | `periodicity` | 55 | 10 / 0 / 0 / 0 | 10 |
| **Total** | | 21 setups | 652 (of 677) | | **247** |

Lifetime trials on this dataset: **570** of 1,000 (323 before Round 2, 247 in Round 2).

**Dropped before testing** (full table with reasons in `research/IDEA_BANK_ROUND2.md`, section 5):

- Cannot average 1 trade a day: every standalone event trade (CPI, jobs report, FOMC, EIA), the opening-gap study, the last-half-hour trade. TradeDay also liquidates positions around tier-1 news.
- Already closed in Round 1: Globex range breakout/fade at the US open, first 30 minutes predicting the last 30.
- Tweaks of closed setups: mid-session continuation, volatility-squeeze breakout, signed-volume breakout.
- Needs data we do not have: order-book and trade-side ideas, VIX, breadth and macro regimes.
- Two-leg spread trades and cross-market setups on MCL.

**Kronos ran.** The speed probe projected 0.7 hours (skip rule: 2 hours), so 23,424 forecasts were made on the CPU for the four index micros.

**Vibe-Trading alphas:** 3 were translated and run (alpha101 #2, #34, #38) and #33 is the same thing as `xs_rev`. The rest do not translate: they rank raw price or volume levels, or need industry, market-cap or long-window data (table in the idea bank).

## 4. Funnel counts

Stage A tested each setup alone on screening data against the same entries with a random direction.

| Family | Variants x markets registered | Dropped by the activity pre-check (not run) | Run in Stage A | Lift z of 2 or more | Advanced from A | Advanced from B | Advanced from C | Winners |
|---|---|---|---|---|---|---|---|---|
| 1. Cross-market | 52 | 15 | 37 | 0 | 0 | 0 | 0 | 0 |
| 2. Cross-sectional ranking | 45 | 4 | 41 | 1 | 0 | 0 | 0 | 0 |
| 3. Sessions | 40 | 0 | 40 | 0 | 0 | 0 | 0 | 0 |
| 4. Scheduled events | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 5. Intraday momentum | 10 | 5 | 5 | 1 | 1 | 1 | 1 | 0 |
| 6. Regime switching | 20 | 0 | 20 | 0 | 0 | 0 | 0 | 0 |
| 8. Machine learning | 40 | 0 | 40 | 1 | 1 | 0 | 0 | 0 |
| 9. Kronos | 8 | 0 | 8 | 0 | 0 | 0 | 0 | 0 |
| 10. Other documented effects | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 |
| **Total** | 225 | 24 | 201 | 3 | 2 | 1 | 1 | 0 |

Stage A by market (setups run / advanced):

| Family | MES | MNQ | MYM | M2K | MCL |
|---|---|---|---|---|---|
| 1. Cross-market | 8 / 0 | 8 / 0 | 10 / 0 | 11 / 0 | - |
| 2. Cross-sectional ranking | 5 / 0 | 9 / 0 | 9 / 0 | 9 / 0 | 9 / 0 |
| 3. Sessions | 8 / 0 | 8 / 0 | 8 / 0 | 8 / 0 | 8 / 0 |
| 4. Scheduled events | - | - | - | - | - |
| 5. Intraday momentum | 1 / 0 | 1 / 1 | 1 / 0 | 1 / 0 | 1 / 0 |
| 6. Regime switching | 4 / 0 | 4 / 0 | 4 / 0 | 4 / 0 | 4 / 0 |
| 8. Machine learning | 8 / 1 | 8 / 0 | 8 / 0 | 8 / 0 | 8 / 0 |
| 9. Kronos | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 | - |
| 10. Other documented effects | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |

Why setups died in Stage A (a setup can fail several tests):

| Reason | Setups |
|---|---|
| lift over random below z 2.0 | 198 |
| no profit before costs | 163 |
| no neighbour with lift (not a plateau) | 153 |
| lift not positive in both halves | 140 |
| dropped by the activity pre-check (signals cannot give 1 trade a day) | 24 |
| fewer than 1 trades per day (activity gate) | 10 |

### Stage A detail: every setup, best lift first

Lift = expectancy per trade before costs minus the random-direction baseline, at 1 contract. z = lift in standard errors. Target-first rates are the Time Machine numbers (equal stop and target, so break-even is 50%).

| Family | Market | Setup | Parameters | Trades / day | Trades | Gross exp. | Net exp. | Lift | z | Target first (setup / random) | Time Machine verdict | Result |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| xsec | MYM | `xs_a2` | bar=15 | 2.47 | 1230 | $2.77 | $1.27 | $4.03 | 2.19 | 46% / 43% | +2.2 pts (coin flip) | no neighbour with lift (not a plateau) |
| imom | MNQ | `noise_break` | mult=1.0 | 1.21 | 601 | $14.27 | $12.77 | $16.21 | 2.09 | 47% / 42% | +6.1 pts (leans) | **advanced** |
| ml | MES | `ml` | fs=cross, h=30, model=deep | 1.87 | 932 | $0.40 | -$1.10 | $3.02 | 2.05 | 51% / 46% | +1.2 pts (coin flip) | **advanced** |
| sess | MCL | `asia_fade` | buf=0.05 | 0.96 | 495 | $4.50 | $3.00 | $7.44 | 1.80 | 53% / 48% | +2.7 pts (coin flip) | fewer than 1 trades per day (activity gate); lift over random below z 2.0 |
| xmkt | MNQ | `x_spread_rev` | win=60, z=2.5 | 2.52 | 1255 | $2.07 | $0.57 | $3.60 | 1.65 | 51% / 48% | +1.9 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| xmkt | MES | `x_spread_rev` | win=60, z=2.5 | 2.71 | 1349 | -$0.94 | -$2.44 | $1.85 | 1.63 | 48% / 46% | -1.0 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| imom | MES | `noise_break` | mult=1.0 | 1.21 | 602 | $5.78 | $4.28 | $6.69 | 1.62 | 48% / 44% | +4.1 pts (coin flip) | lift over random below z 2.0 |
| xmkt | MNQ | `x_conf_break` | near=0.05 | 1.94 | 965 | $8.28 | $6.78 | $9.86 | 1.61 | 46% / 42% | +3.1 pts (coin flip) | lift over random below z 2.0 |
| xsec | MCL | `xs_voladj` | look=60 | 2.36 | 1219 | $1.73 | $0.23 | $3.99 | 1.60 | 43% / 39% | +2.7 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| ml | MNQ | `ml` | fs=cross, h=15, model=shallow | 2.04 | 1016 | $1.87 | $0.37 | $3.09 | 1.44 | 52% / 49% | +2.4 pts (coin flip) | lift over random below z 2.0 |
| xsec | MYM | `xs_a38` | bar=15 | 2.59 | 1292 | $1.67 | $0.17 | $2.92 | 1.43 | 46% / 43% | +2.5 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| xsec | MES | `xs_mom` | look=30 | 1.02 | 508 | $2.86 | $1.36 | $5.05 | 1.28 | 41% / 38% | +2.8 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| regime | M2K | `rs_daily` | gate=er | 1.51 | 753 | $1.97 | $0.47 | $3.05 | 1.28 | 42% / 39% | +3.0 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| ml | MES | `ml` | fs=own, h=30, model=deep | 1.83 | 909 | -$0.85 | -$2.35 | $1.71 | 1.24 | 49% / 46% | -1.3 pts (coin flip) | lift over random below z 2.0; no profit before costs |
| sess | MCL | `asia_fade` | buf=0.0 | 1.24 | 640 | $1.68 | $0.18 | $4.31 | 1.17 | 51% / 48% | +1.5 pts (coin flip) | lift over random below z 2.0 |
| xmkt | MES | `x_conf_break` | near=0.05 | 2.13 | 1060 | $0.09 | -$1.41 | $3.48 | 1.10 | 44% / 42% | +0.5 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| ml | MNQ | `ml` | fs=cross, h=15, model=deep | 2.19 | 1093 | $1.61 | $0.11 | $2.48 | 1.08 | 52% / 49% | +2.3 pts (coin flip) | lift over random below z 2.0 |
| sess | MYM | `asia_fade` | buf=0.05 | 0.81 | 401 | $3.69 | $2.19 | $4.22 | 1.04 | 54% / 49% | +4.4 pts (coin flip) | fewer than 1 trades per day (activity gate); lift over random below z 2.0; no neighbour with lift (not a plateau) |
| xmkt | MNQ | `x_conf_break` | near=0.1 | 2.09 | 1039 | $5.81 | $4.31 | $6.98 | 1.04 | 45% / 43% | +1.9 pts (coin flip) | lift over random below z 2.0 |
| ml | MCL | `ml` | fs=own, h=15, model=shallow | 1.79 | 924 | -$1.69 | -$3.19 | $1.26 | 1.00 | 46% / 45% | -3.5 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xmkt | MYM | `x_conf_break` | near=0.1 | 2.06 | 1027 | $1.18 | -$0.32 | $2.29 | 0.99 | 45% / 43% | +1.1 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| sess | M2K | `asia_fade` | buf=0.05 | 0.78 | 389 | $2.26 | $0.76 | $3.36 | 0.98 | 52% / 49% | +2.4 pts (coin flip) | fewer than 1 trades per day (activity gate); lift over random below z 2.0; no neighbour with lift (not a plateau) |
| xsec | MCL | `xs_mom` | look=90 | 2.17 | 1118 | $0.79 | -$0.71 | $2.53 | 0.98 | 40% / 38% | +1.6 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| xsec | MYM | `xs_a34` | bar=15 | 2.66 | 1327 | $0.47 | -$1.03 | $1.93 | 0.94 | 46% / 44% | +0.7 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| sess | MNQ | `handoff_rev` | k=0.1 | 1.23 | 615 | $5.76 | $4.26 | $7.81 | 0.93 | 51% / 49% | +1.4 pts (coin flip) | lift over random below z 2.0; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xmkt | MES | `x_catchup` | k=5, z=2.5 | 2.48 | 1237 | -$1.97 | -$3.47 | $1.11 | 0.92 | 48% / 46% | -2.1 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| xsec | MCL | `xs_voladj` | look=120 | 1.88 | 969 | $0.44 | -$1.06 | $2.53 | 0.92 | 37% / 35% | +1.3 pts (coin flip) | lift over random below z 2.0 |
| regime | MNQ | `rs_intra` | er_hi=0.3, er_lo=0.12 | 1.80 | 898 | $4.25 | $2.75 | $5.26 | 0.86 | 45% / 43% | +2.2 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| xmkt | MES | `x_conf_break` | near=0.1 | 2.26 | 1127 | -$0.59 | -$2.09 | $2.81 | 0.83 | 44% / 43% | +0.0 pts (coin flip) | lift over random below z 2.0; no profit before costs |
| ml | MES | `ml` | fs=cross, h=15, model=shallow | 1.96 | 978 | -$1.76 | -$3.26 | $1.08 | 0.79 | 47% / 46% | -3.1 pts (coin flip) | lift over random below z 2.0; no profit before costs |
| xmkt | MYM | `x_spread_rev` | win=60, z=2.0 | 2.93 | 1461 | -$0.36 | -$1.86 | $0.59 | 0.77 | 49% / 48% | -0.6 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| xmkt | MES | `x_spread_rev` | win=60, z=2.0 | 2.94 | 1462 | -$1.39 | -$2.89 | $1.09 | 0.77 | 48% / 47% | -1.8 pts (coin flip) | lift over random below z 2.0; no profit before costs |
| regime | MES | `rs_intra` | er_hi=0.3, er_lo=0.12 | 1.79 | 889 | -$0.20 | -$1.70 | $2.76 | 0.77 | 42% / 41% | -0.3 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| xmkt | MES | `x_catchup` | k=5, z=2.0 | 2.85 | 1421 | -$2.42 | -$3.92 | $0.95 | 0.76 | 47% / 45% | -3.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| sess | M2K | `asia_fade` | buf=0.0 | 1.13 | 563 | $1.79 | $0.29 | $2.17 | 0.72 | 52% / 50% | +2.2 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| sess | M2K | `handoff_mom` | k=0.1 | 1.20 | 599 | $1.04 | -$0.46 | $2.02 | 0.71 | 52% / 49% | +1.9 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| xmkt | M2K | `x_spread_rev` | win=60, z=2.0 | 2.93 | 1457 | -$0.34 | -$1.84 | $0.54 | 0.70 | 50% / 48% | -0.4 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| ml | MCL | `ml` | fs=own, h=30, model=deep | 1.84 | 947 | -$1.04 | -$2.54 | $0.77 | 0.67 | 48% / 47% | -1.5 pts (coin flip) | lift over random below z 2.0; no profit before costs |
| ml | MYM | `ml` | fs=cross, h=30, model=deep | 1.74 | 867 | -$0.50 | -$2.00 | $0.62 | 0.66 | 49% / 47% | -0.9 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| regime | MNQ | `rs_intra` | er_hi=0.4, er_lo=0.08 | 1.13 | 565 | $5.11 | $3.61 | $5.51 | 0.66 | 45% / 43% | +2.0 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| sess | MNQ | `asia_break` | buf=0.0 | 1.43 | 714 | $2.53 | $1.03 | $4.42 | 0.65 | 51% / 49% | +1.3 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| xmkt | MYM | `x_conf_break` | near=0.05 | 1.91 | 950 | $0.48 | -$1.02 | $1.64 | 0.63 | 45% / 43% | +0.6 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| xmkt | MYM | `x_catchup` | k=5, z=2.5 | 2.70 | 1347 | -$0.48 | -$1.98 | $0.55 | 0.63 | 49% / 48% | -0.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| xmkt | MYM | `x_catchup` | k=5, z=2.0 | 2.90 | 1442 | -$0.58 | -$2.08 | $0.53 | 0.62 | 49% / 48% | -0.9 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| xsec | MES | `xs_a2` | bar=15 | 2.49 | 1239 | -$0.54 | -$2.04 | $1.82 | 0.60 | 44% / 43% | +0.3 pts (coin flip) | lift over random below z 2.0; no profit before costs |
| xmkt | MES | `x_spread_rev` | win=120, z=2.0 | 2.82 | 1402 | -$2.62 | -$4.12 | $0.68 | 0.59 | 46% / 45% | -3.9 pts (coin flip) | lift over random below z 2.0; no profit before costs |
| ml | MNQ | `ml` | fs=own, h=15, model=shallow | 1.88 | 937 | -$0.02 | -$1.52 | $1.21 | 0.59 | 50% / 49% | +0.5 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| sess | MCL | `handoff_rev` | k=0.0 | 1.86 | 960 | -$0.99 | -$2.49 | $1.71 | 0.58 | 49% / 48% | -0.4 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| regime | MCL | `rs_daily` | gate=rv | 1.13 | 583 | -$0.60 | -$2.10 | $1.62 | 0.56 | 40% / 39% | -0.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| sess | MYM | `handoff_mom` | k=0.1 | 1.26 | 627 | $0.08 | -$1.42 | $1.75 | 0.54 | 49% / 49% | -0.4 pts (coin flip) | lift over random below z 2.0; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MES | `ml` | fs=cross, h=15, model=deep | 2.07 | 1031 | -$1.95 | -$3.45 | $0.72 | 0.54 | 47% / 46% | -2.8 pts (coin flip) | lift over random below z 2.0; no profit before costs |
| kronos | M2K | `kronos` | h=6 | 2.56 | 1275 | -$0.48 | -$1.98 | $0.40 | 0.52 | 49% / 48% | -0.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MNQ | `asia_break` | buf=0.05 | 1.24 | 616 | $2.41 | $0.91 | $3.69 | 0.50 | 51% / 50% | +1.3 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| ml | MCL | `ml` | fs=own, h=30, model=shallow | 1.47 | 757 | -$1.03 | -$2.53 | $0.64 | 0.48 | 48% / 47% | -1.9 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| other | MES | `periodicity` | days=30 | 2.53 | 1261 | -$2.19 | -$3.69 | $0.58 | 0.48 | 47% / 46% | -2.7 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xmkt | MYM | `x_spread_rev` | win=120, z=2.0 | 2.67 | 1331 | -$0.81 | -$2.31 | $0.41 | 0.47 | 48% / 47% | -1.7 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MYM | `asia_fade` | buf=0.0 | 1.15 | 571 | $1.29 | -$0.21 | $1.40 | 0.46 | 52% / 50% | +2.0 pts (coin flip) | lift over random below z 2.0; lift not positive in both halves |
| ml | MYM | `ml` | fs=cross, h=30, model=shallow | 1.49 | 740 | -$0.35 | -$1.85 | $0.46 | 0.45 | 48% / 48% | -1.7 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | MYM | `xs_rev` | look=90 | 1.67 | 833 | $0.75 | -$0.75 | $1.08 | 0.44 | 39% / 39% | +0.2 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| other | MNQ | `periodicity` | days=30 | 2.49 | 1241 | -$0.09 | -$1.59 | $0.94 | 0.43 | 50% / 49% | +0.6 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| ml | MES | `ml` | fs=own, h=15, model=shallow | 1.83 | 910 | -$2.23 | -$3.73 | $0.62 | 0.43 | 47% / 45% | -3.1 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| ml | M2K | `ml` | fs=own, h=15, model=shallow | 1.87 | 933 | -$0.67 | -$2.17 | $0.32 | 0.43 | 48% / 47% | -1.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | MNQ | `xs_voladj` | look=60 | 2.01 | 999 | $2.87 | $1.37 | $2.25 | 0.42 | 40% / 40% | +0.8 pts (coin flip) | lift over random below z 2.0; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | M2K | `ml` | fs=cross, h=15, model=shallow | 2.01 | 1000 | -$0.84 | -$2.34 | $0.29 | 0.38 | 48% / 47% | -2.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MCL | `ml` | fs=cross, h=15, model=shallow | 1.94 | 999 | -$2.02 | -$3.52 | $0.42 | 0.37 | 46% / 45% | -3.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| other | MNQ | `periodicity` | days=10 | 2.65 | 1322 | -$0.39 | -$1.89 | $0.80 | 0.37 | 50% / 49% | +0.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | M2K | `xs_rev` | look=30 | 2.03 | 1013 | -$0.55 | -$2.05 | $0.59 | 0.35 | 38% / 38% | -1.0 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MES | `asia_fade` | buf=0.05 | 0.77 | 384 | $0.09 | -$1.41 | $1.93 | 0.34 | 50% / 49% | +0.4 pts (coin flip) | fewer than 1 trades per day (activity gate); lift over random below z 2.0; lift not positive in both halves; no neighbour with lift (not a p |
| xmkt | M2K | `x_spread_rev` | win=120, z=2.0 | 2.67 | 1329 | -$0.74 | -$2.24 | $0.24 | 0.33 | 47% / 47% | -1.9 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| kronos | M2K | `kronos` | h=3 | 2.19 | 1089 | -$0.57 | -$2.07 | $0.29 | 0.32 | 48% / 48% | -1.3 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| kronos | MNQ | `kronos` | h=6 | 2.68 | 1333 | -$0.52 | -$2.02 | $0.74 | 0.32 | 50% / 49% | -0.1 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | M2K | `ml` | fs=cross, h=30, model=deep | 1.89 | 943 | -$0.88 | -$2.38 | $0.25 | 0.32 | 48% / 47% | -1.7 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MNQ | `asia_fade` | buf=0.05 | 0.76 | 380 | -$0.83 | -$2.33 | $3.13 | 0.31 | 49% / 49% | -0.5 pts (coin flip) | fewer than 1 trades per day (activity gate); lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| sess | MES | `handoff_mom` | k=0.0 | 1.76 | 877 | -$1.32 | -$2.82 | $1.26 | 0.31 | 49% / 48% | -0.9 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| ml | M2K | `ml` | fs=own, h=30, model=deep | 1.77 | 880 | -$0.71 | -$2.21 | $0.22 | 0.30 | 49% / 48% | -1.1 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MES | `handoff_mom` | k=0.1 | 1.28 | 639 | -$1.98 | -$3.48 | $1.33 | 0.30 | 49% / 48% | -1.1 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| sess | MES | `asia_break` | buf=0.0 | 1.50 | 749 | -$1.60 | -$3.10 | $1.10 | 0.29 | 49% / 48% | -1.1 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| xmkt | M2K | `x_conf_break` | near=0.1 | 1.99 | 991 | -$0.52 | -$2.02 | $0.54 | 0.29 | 41% / 42% | -1.1 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| ml | MNQ | `ml` | fs=cross, h=30, model=deep | 2.09 | 1041 | -$0.70 | -$2.20 | $0.61 | 0.28 | 49% / 49% | -0.5 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| xsec | MES | `xs_a38` | bar=15 | 1.60 | 799 | -$2.00 | -$3.50 | $0.88 | 0.27 | 40% / 40% | -1.4 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| xsec | M2K | `xs_mom` | look=90 | 1.47 | 734 | -$0.66 | -$2.16 | $0.58 | 0.27 | 36% / 35% | -0.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| xsec | MNQ | `xs_mom` | look=90 | 1.66 | 827 | $1.10 | -$0.40 | $1.43 | 0.25 | 39% / 38% | +0.6 pts (coin flip) | lift over random below z 2.0; lift not positive in both halves; no neighbour with lift (not a plateau) |
| regime | MYM | `rs_daily` | gate=er | 1.70 | 845 | $0.24 | -$1.26 | $0.65 | 0.25 | 43% / 42% | +1.3 pts (coin flip) | lift over random below z 2.0; no neighbour with lift (not a plateau) |
| xmkt | M2K | `x_conf_break` | near=0.05 | 1.84 | 914 | -$0.77 | -$2.27 | $0.53 | 0.24 | 42% / 41% | -0.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| ml | MYM | `ml` | fs=own, h=15, model=shallow | 1.82 | 906 | -$0.46 | -$1.96 | $0.24 | 0.23 | 48% / 48% | -1.5 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| ml | MYM | `ml` | fs=cross, h=15, model=shallow | 1.94 | 968 | -$0.39 | -$1.89 | $0.18 | 0.21 | 49% / 49% | -1.1 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MYM | `ml` | fs=own, h=30, model=deep | 1.62 | 805 | -$1.11 | -$2.61 | $0.22 | 0.21 | 47% / 47% | -2.1 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | MCL | `xs_mom` | look=30 | 2.52 | 1298 | -$1.06 | -$2.56 | $0.53 | 0.20 | 43% / 42% | -0.3 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | M2K | `ml` | fs=own, h=15, model=deep | 2.06 | 1027 | -$0.72 | -$2.22 | $0.15 | 0.19 | 48% / 48% | -1.4 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MNQ | `handoff_mom` | k=0.0 | 1.70 | 845 | -$0.29 | -$1.79 | $1.29 | 0.19 | 50% / 49% | +0.4 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | M2K | `asia_break` | buf=0.0 | 1.47 | 732 | -$0.71 | -$2.21 | $0.46 | 0.18 | 49% / 49% | -1.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MYM | `handoff_rev` | k=0.1 | 1.26 | 627 | -$1.53 | -$3.03 | $0.57 | 0.17 | 49% / 48% | -0.7 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| regime | MYM | `rs_intra` | er_hi=0.3, er_lo=0.12 | 1.76 | 877 | -$0.17 | -$1.67 | $0.43 | 0.17 | 42% / 42% | -0.7 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | M2K | `xs_voladj` | look=120 | 1.38 | 686 | -$0.56 | -$2.06 | $0.41 | 0.17 | 33% / 33% | +0.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| kronos | MNQ | `kronos` | h=3 | 2.21 | 1100 | -$1.19 | -$2.69 | $0.35 | 0.16 | 49% / 48% | -0.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MCL | `handoff_mom` | k=0.1 | 1.45 | 750 | -$1.61 | -$3.11 | $0.53 | 0.14 | 49% / 48% | -0.9 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MCL | `handoff_rev` | k=0.1 | 1.45 | 748 | -$1.61 | -$3.11 | $0.48 | 0.12 | 49% / 49% | -0.9 pts (coin flip) | lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| sess | M2K | `handoff_mom` | k=0.0 | 1.68 | 837 | -$0.18 | -$1.68 | $0.33 | 0.12 | 51% / 50% | +1.0 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| regime | MES | `rs_intra` | er_hi=0.4, er_lo=0.08 | 1.13 | 561 | -$1.91 | -$3.41 | $0.52 | 0.12 | 42% / 42% | -1.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xmkt | MNQ | `x_spread_rev` | win=60, z=2.0 | 2.93 | 1460 | -$0.85 | -$2.35 | $0.19 | 0.09 | 49% / 49% | -0.4 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| xmkt | M2K | `x_spread_rev` | win=60, z=2.5 | 2.55 | 1272 | -$0.87 | -$2.37 | $0.06 | 0.08 | 47% / 47% | -2.4 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MYM | `ml` | fs=cross, h=15, model=deep | 2.17 | 1079 | -$0.85 | -$2.35 | $0.07 | 0.07 | 48% / 48% | -1.4 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MCL | `ml` | fs=cross, h=30, model=shallow | 1.51 | 778 | -$1.76 | -$3.26 | $0.09 | 0.07 | 46% / 47% | -3.5 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| regime | MCL | `rs_intra` | er_hi=0.3, er_lo=0.12 | 1.84 | 947 | -$1.68 | -$3.18 | $0.18 | 0.07 | 41% / 42% | -2.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MYM | `handoff_mom` | k=0.0 | 1.75 | 873 | -$0.75 | -$2.25 | $0.11 | 0.04 | 49% / 49% | -1.1 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | MNQ | `xs_mom` | look=30 | 2.17 | 1079 | -$0.02 | -$1.52 | $0.23 | 0.04 | 40% / 41% | -0.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xmkt | MYM | `x_leader` | leader=MNQ, k=1 | 1.60 | 798 | -$0.99 | -$2.49 | $0.03 | 0.03 | 48% / 48% | -1.9 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xmkt | M2K | `x_leader` | leader=MNQ, k=1 | 1.54 | 766 | -$0.95 | -$2.45 | $0.02 | 0.03 | 48% / 48% | -2.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MCL | `ml` | fs=cross, h=30, model=deep | 1.90 | 981 | -$2.27 | -$3.77 | -$0.01 | -0.01 | 45% / 45% | -4.0 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| sess | M2K | `asia_break` | buf=0.05 | 1.25 | 624 | -$0.82 | -$2.32 | -$0.05 | -0.02 | 49% / 49% | -0.6 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | MNQ | `xs_voladj` | look=120 | 1.60 | 795 | $0.11 | -$1.39 | -$0.11 | -0.02 | 37% / 37% | -0.4 pts (coin flip) | lift over random below z 2.0; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MNQ | `handoff_rev` | k=0.0 | 1.69 | 844 | -$1.26 | -$2.76 | -$0.17 | -0.03 | 49% / 49% | -0.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | MYM | `xs_rev` | look=30 | 2.12 | 1055 | -$1.20 | -$2.70 | -$0.07 | -0.03 | 41% / 41% | -1.0 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MES | `asia_break` | buf=0.05 | 1.27 | 634 | -$1.93 | -$3.43 | -$0.20 | -0.05 | 49% / 49% | -1.1 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| other | MYM | `periodicity` | days=30 | 2.52 | 1257 | -$0.96 | -$2.46 | -$0.05 | -0.06 | 48% / 48% | -2.0 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| imom | MCL | `noise_break` | mult=1.0 | 1.16 | 597 | -$1.55 | -$3.05 | -$0.22 | -0.06 | 43% / 43% | -1.4 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| imom | MYM | `noise_break` | mult=1.0 | 1.27 | 630 | -$1.00 | -$2.50 | -$0.21 | -0.08 | 43% / 43% | -1.4 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| xsec | MNQ | `xs_a2` | bar=15 | 2.46 | 1227 | -$2.02 | -$3.52 | -$0.46 | -0.08 | 43% / 43% | -0.6 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| regime | MNQ | `rs_daily` | gate=er | 1.61 | 803 | -$2.65 | -$4.15 | -$0.53 | -0.09 | 41% / 41% | -0.6 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xmkt | M2K | `x_leader` | leader=MNQ, k=3 | 1.35 | 671 | -$0.76 | -$2.26 | -$0.09 | -0.09 | 48% / 49% | -2.3 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MNQ | `ml` | fs=own, h=30, model=deep | 1.90 | 948 | -$0.96 | -$2.46 | -$0.21 | -0.09 | 49% / 49% | -0.6 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| regime | MES | `rs_daily` | gate=er | 1.56 | 777 | -$2.23 | -$3.73 | -$0.38 | -0.10 | 43% / 42% | +0.0 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| regime | MYM | `rs_daily` | gate=rv | 0.97 | 484 | -$0.37 | -$1.87 | -$0.29 | -0.10 | 42% / 43% | -0.5 pts (coin flip) | fewer than 1 trades per day (activity gate); lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neig |
| xmkt | MYM | `x_catchup` | k=15, z=2.0 | 2.71 | 1348 | -$0.88 | -$2.38 | -$0.11 | -0.11 | 48% / 49% | -1.9 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MES | `ml` | fs=own, h=15, model=deep | 2.03 | 1009 | -$2.98 | -$4.48 | -$0.14 | -0.12 | 45% / 46% | -4.9 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| regime | M2K | `rs_intra` | er_hi=0.3, er_lo=0.12 | 1.71 | 853 | -$0.95 | -$2.45 | -$0.34 | -0.16 | 41% / 41% | -0.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| other | M2K | `periodicity` | days=10 | 2.67 | 1330 | -$1.13 | -$2.63 | -$0.14 | -0.17 | 48% / 47% | -1.7 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| other | MYM | `periodicity` | days=10 | 2.71 | 1352 | -$1.04 | -$2.54 | -$0.15 | -0.17 | 47% / 48% | -2.3 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | MNQ | `xs_rev` | look=30 | 2.16 | 1078 | -$1.81 | -$3.31 | -$0.93 | -0.18 | 41% / 41% | +0.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | M2K | `ml` | fs=own, h=30, model=shallow | 1.49 | 740 | -$1.16 | -$2.66 | -$0.16 | -0.18 | 47% / 47% | -2.4 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MCL | `asia_break` | buf=0.05 | 1.48 | 765 | -$3.53 | -$5.03 | -$0.57 | -0.18 | 47% / 48% | -2.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MES | `ml` | fs=own, h=30, model=shallow | 1.52 | 759 | -$2.45 | -$3.95 | -$0.30 | -0.18 | 47% / 46% | -2.5 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| other | MES | `periodicity` | days=10 | 2.71 | 1349 | -$2.82 | -$4.32 | -$0.23 | -0.19 | 46% / 46% | -3.3 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MNQ | `asia_fade` | buf=0.0 | 1.07 | 533 | -$2.24 | -$3.74 | -$1.58 | -0.19 | 49% / 50% | -0.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | M2K | `ml` | fs=cross, h=15, model=deep | 2.16 | 1076 | -$1.09 | -$2.59 | -$0.16 | -0.19 | 47% / 48% | -2.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| other | MCL | `periodicity` | days=30 | 2.09 | 1080 | -$2.17 | -$3.67 | -$0.23 | -0.19 | 46% / 46% | -3.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MES | `asia_fade` | buf=0.0 | 1.11 | 552 | -$3.26 | -$4.76 | -$0.90 | -0.19 | 48% / 49% | -1.4 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xmkt | MES | `x_catchup` | k=15, z=2.0 | 2.67 | 1329 | -$2.42 | -$3.92 | -$0.24 | -0.21 | 47% / 47% | -2.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MYM | `handoff_rev` | k=0.0 | 1.76 | 876 | -$1.16 | -$2.66 | -$0.57 | -0.22 | 50% / 49% | -0.4 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | MYM | `xs_mom` | look=30 | 2.12 | 1057 | -$1.29 | -$2.79 | -$0.48 | -0.22 | 40% / 41% | -1.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MES | `handoff_rev` | k=0.1 | 1.29 | 642 | -$3.39 | -$4.89 | -$0.96 | -0.23 | 48% / 49% | -1.6 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MES | `ml` | fs=cross, h=30, model=shallow | 1.58 | 787 | -$2.80 | -$4.30 | -$0.35 | -0.25 | 46% / 46% | -3.3 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| xmkt | MNQ | `x_spread_rev` | win=120, z=2.0 | 2.66 | 1323 | -$2.11 | -$3.61 | -$0.61 | -0.28 | 48% / 48% | -1.7 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| regime | M2K | `rs_intra` | er_hi=0.4, er_lo=0.08 | 1.04 | 517 | -$1.42 | -$2.92 | -$0.75 | -0.29 | 40% / 41% | -2.4 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MNQ | `ml` | fs=own, h=30, model=shallow | 1.66 | 826 | -$1.95 | -$3.45 | -$0.82 | -0.31 | 48% / 48% | -1.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| xsec | MNQ | `xs_rev` | look=90 | 1.66 | 827 | -$3.56 | -$5.06 | -$1.81 | -0.31 | 37% / 38% | -1.6 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MCL | `handoff_mom` | k=0.0 | 1.86 | 962 | -$2.65 | -$4.15 | -$1.13 | -0.33 | 48% / 49% | -1.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | M2K | `xs_mom` | look=30 | 2.05 | 1021 | -$1.63 | -$3.13 | -$0.67 | -0.36 | 38% / 38% | -1.3 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MYM | `asia_break` | buf=0.0 | 1.51 | 752 | -$1.76 | -$3.26 | -$1.06 | -0.36 | 48% / 50% | -2.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MYM | `ml` | fs=own, h=30, model=shallow | 1.24 | 619 | -$1.55 | -$3.05 | -$0.43 | -0.36 | 46% / 48% | -4.0 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | M2K | `xs_voladj` | look=60 | 1.85 | 920 | -$1.15 | -$2.65 | -$0.73 | -0.38 | 36% / 37% | -1.3 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | M2K | `xs_rev` | look=90 | 1.47 | 732 | -$1.98 | -$3.48 | -$0.93 | -0.39 | 33% / 35% | -3.1 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MCL | `ml` | fs=own, h=15, model=deep | 2.06 | 1065 | -$2.62 | -$4.12 | -$0.51 | -0.43 | 45% / 46% | -5.0 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| xmkt | MYM | `x_leader` | leader=MNQ, k=3 | 1.47 | 730 | -$1.51 | -$3.01 | -$0.54 | -0.48 | 46% / 48% | -3.7 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | M2K | `handoff_rev` | k=0.0 | 1.68 | 839 | -$1.42 | -$2.92 | -$1.09 | -0.50 | 48% / 50% | -2.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | M2K | `xs_a38` | bar=15 | 2.59 | 1291 | -$1.69 | -$3.19 | -$0.89 | -0.51 | 41% / 42% | -1.7 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| xsec | MCL | `xs_a34` | bar=15 | 2.70 | 1393 | -$3.18 | -$4.68 | -$1.18 | -0.52 | 44% / 45% | -2.3 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MCL | `ml` | fs=cross, h=15, model=deep | 2.17 | 1119 | -$2.98 | -$4.48 | -$0.61 | -0.55 | 44% / 45% | -5.4 pts (leans) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| kronos | MYM | `kronos` | h=3 | 2.10 | 1045 | -$1.65 | -$3.15 | -$0.53 | -0.56 | 47% / 48% | -2.9 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MCL | `asia_break` | buf=0.0 | 1.65 | 853 | -$3.55 | -$5.05 | -$2.04 | -0.58 | 48% / 49% | -2.1 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| imom | M2K | `noise_break` | mult=1.0 | 1.33 | 661 | -$1.88 | -$3.38 | -$1.30 | -0.60 | 40% / 42% | -2.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| xmkt | MYM | `x_spread_rev` | win=60, z=2.5 | 2.57 | 1279 | -$1.69 | -$3.19 | -$0.59 | -0.62 | 46% / 48% | -3.5 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MYM | `ml` | fs=own, h=15, model=deep | 2.02 | 1008 | -$1.54 | -$3.04 | -$0.49 | -0.63 | 47% / 48% | -3.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| regime | MYM | `rs_intra` | er_hi=0.4, er_lo=0.08 | 1.10 | 550 | -$2.58 | -$4.08 | -$2.35 | -0.66 | 40% / 43% | -3.6 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| regime | MES | `rs_daily` | gate=rv | 1.00 | 497 | -$5.08 | -$6.58 | -$2.66 | -0.67 | 39% / 41% | -4.4 pts (coin flip) | fewer than 1 trades per day (activity gate); lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neig |
| xsec | MES | `xs_a34` | bar=15 | 2.67 | 1328 | -$4.85 | -$6.35 | -$2.12 | -0.68 | 43% / 44% | -2.5 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | M2K | `handoff_rev` | k=0.1 | 1.20 | 597 | -$2.19 | -$3.69 | -$1.93 | -0.71 | 47% / 50% | -2.6 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MES | `handoff_rev` | k=0.0 | 1.76 | 878 | -$4.16 | -$5.66 | -$2.41 | -0.71 | 48% / 49% | -1.9 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MYM | `asia_break` | buf=0.05 | 1.34 | 665 | -$2.75 | -$4.25 | -$2.22 | -0.72 | 46% / 49% | -3.4 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | M2K | `ml` | fs=cross, h=30, model=shallow | 1.58 | 789 | -$1.63 | -$3.13 | -$0.61 | -0.73 | 46% / 47% | -4.1 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| regime | MCL | `rs_daily` | gate=er | 1.63 | 841 | -$3.46 | -$4.96 | -$2.24 | -0.74 | 39% / 40% | -2.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | MYM | `xs_voladj` | look=60 | 1.90 | 947 | -$2.76 | -$4.26 | -$1.81 | -0.78 | 38% / 39% | -2.6 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | MCL | `xs_rev` | look=30 | 2.50 | 1291 | -$3.63 | -$5.13 | -$1.75 | -0.78 | 40% / 42% | -3.4 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | MNQ | `xs_a38` | bar=15 | 2.70 | 1346 | -$5.70 | -$7.20 | -$4.17 | -0.78 | 44% / 44% | -1.5 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| xsec | MYM | `xs_mom` | look=90 | 1.68 | 836 | -$3.33 | -$4.83 | -$2.11 | -0.79 | 37% / 38% | -2.6 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| other | M2K | `periodicity` | days=30 | 2.54 | 1263 | -$1.60 | -$3.10 | -$0.63 | -0.79 | 46% / 47% | -3.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xmkt | M2K | `x_catchup` | k=15, z=2.0 | 2.76 | 1375 | -$1.76 | -$3.26 | -$0.56 | -0.80 | 46% / 47% | -4.2 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| regime | MCL | `rs_intra` | er_hi=0.4, er_lo=0.08 | 1.18 | 607 | -$5.36 | -$6.86 | -$2.89 | -0.80 | 39% / 41% | -5.2 pts (leans) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xmkt | MNQ | `x_catchup` | k=5, z=2.5 | 2.71 | 1351 | -$2.71 | -$4.21 | -$1.63 | -0.80 | 48% / 49% | -2.0 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| sess | MNQ | `handoff_mom` | k=0.1 | 1.24 | 616 | -$6.98 | -$8.48 | -$6.90 | -0.81 | 48% / 50% | -1.6 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | M2K | `xs_a34` | bar=15 | 2.67 | 1332 | -$2.97 | -$4.47 | -$1.72 | -0.84 | 41% / 43% | -3.5 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| kronos | MES | `kronos` | h=6 | 2.58 | 1283 | -$4.03 | -$5.53 | -$1.00 | -0.85 | 44% / 46% | -6.0 pts (leans) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| kronos | MES | `kronos` | h=3 | 2.17 | 1083 | -$4.15 | -$5.65 | -$1.20 | -0.91 | 44% / 46% | -5.7 pts (leans) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| kronos | MYM | `kronos` | h=6 | 2.50 | 1245 | -$2.08 | -$3.58 | -$0.79 | -0.93 | 45% / 47% | -4.7 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | M2K | `xs_a2` | bar=15 | 2.46 | 1223 | -$3.02 | -$4.52 | -$1.94 | -0.97 | 39% / 42% | -3.7 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| xmkt | M2K | `x_catchup` | k=5, z=2.5 | 2.68 | 1335 | -$1.92 | -$3.42 | -$0.80 | -1.02 | 45% / 48% | -4.7 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | MES | `xs_rev` | look=30 | 1.01 | 505 | -$7.85 | -$9.35 | -$4.70 | -1.04 | 34% / 38% | -6.2 pts (leans) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MNQ | `ml` | fs=cross, h=30, model=shallow | 1.82 | 907 | -$3.46 | -$4.96 | -$2.35 | -1.05 | 46% / 49% | -3.7 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| other | MCL | `periodicity` | days=10 | 2.40 | 1240 | -$3.25 | -$4.75 | -$1.14 | -1.11 | 44% / 46% | -5.0 pts (leans) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xmkt | M2K | `x_div_fade` | near=0.05 | 0.77 | 384 | -$4.39 | -$5.89 | -$3.70 | -1.12 | 39% / 41% | -4.0 pts (coin flip) | fewer than 1 trades per day (activity gate); lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neig |
| xsec | MCL | `xs_rev` | look=90 | 2.16 | 1112 | -$5.17 | -$6.67 | -$2.57 | -1.12 | 35% / 37% | -5.1 pts (leans) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| ml | MNQ | `ml` | fs=own, h=15, model=deep | 2.10 | 1044 | -$3.28 | -$4.78 | -$2.56 | -1.16 | 47% / 49% | -2.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| xsec | MCL | `xs_a2` | bar=15 | 2.34 | 1208 | -$4.91 | -$6.41 | -$2.99 | -1.18 | 40% / 42% | -2.9 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| regime | M2K | `rs_daily` | gate=rv | 0.93 | 463 | -$4.01 | -$5.51 | -$3.07 | -1.20 | 35% / 39% | -6.2 pts (leans) | fewer than 1 trades per day (activity gate); lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| regime | MNQ | `rs_daily` | gate=rv | 0.99 | 493 | -$8.55 | -$10.05 | -$8.59 | -1.29 | 38% / 41% | -3.6 pts (coin flip) | fewer than 1 trades per day (activity gate); lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neig |
| xsec | MYM | `xs_voladj` | look=120 | 1.44 | 717 | -$4.95 | -$6.45 | -$3.66 | -1.31 | 34% / 37% | -4.8 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xmkt | MNQ | `x_catchup` | k=5, z=2.0 | 2.88 | 1436 | -$3.39 | -$4.89 | -$2.63 | -1.38 | 47% / 49% | -2.5 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | MNQ | `xs_a34` | bar=15 | 2.70 | 1345 | -$8.04 | -$9.54 | -$7.00 | -1.44 | 42% / 45% | -3.3 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xsec | MCL | `xs_a38` | bar=15 | 2.73 | 1407 | -$5.47 | -$6.97 | -$3.58 | -1.46 | 42% / 45% | -4.1 pts (coin flip) | lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| xmkt | MNQ | `x_catchup` | k=15, z=2.0 | 2.77 | 1377 | -$5.87 | -$7.37 | -$4.37 | -2.16 | 45% / 49% | -5.1 pts (leans) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| xmkt | M2K | `x_catchup` | k=5, z=2.0 | 2.91 | 1448 | -$2.76 | -$4.26 | -$1.54 | -2.19 | 43% / 47% | -6.6 pts (leans) | lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |

Dropped by the activity pre-check (most trades a day the raw signals could give, in brackets; not run, not trials):

| Setup | Parameters | Markets |
|---|---|---|
| `x_leader` | leader=MNQ, k=1 | MES (0.59) |
| `x_leader` | leader=MNQ, k=3 | MES (0.56) |
| `x_div_fade` | near=0.05 | MES (0.14), MYM (0.91), MNQ (0.78) |
| `x_div_fade` | near=0.1 | MES (0.02), M2K (0.55), MYM (0.42), MNQ (0.32) |
| `xs_mom` | look=90 | MES (0.89) |
| `xs_rev` | look=90 | MES (0.89) |
| `xs_voladj` | look=60 | MES (0.88) |
| `xs_voladj` | look=120 | MES (0.65) |
| `noise_break` | mult=1.5 | MES (0.90), M2K (0.94), MYM (0.94), MCL (0.85), MNQ (0.95) |
| `x_leader` | leader=MES, k=1 | M2K (0.87), MYM (0.36), MNQ (0.25) |
| `x_leader` | leader=MES, k=3 | M2K (0.81), MYM (0.35), MNQ (0.21) |

### Stage B: context filters (screening data)

EV = expected value per FastPass attempt at $300 risk per trade (39-day evaluation, intraday dip = fail, then 60 funded days).

| Market | Setup | No filter: trades/day, net exp., EV | Filters that helped | Chosen | Chosen: trades/day, net exp., EV | Result |
|---|---|---|---|---|---|---|
| MES | `ml` fs=cross, h=30, model=deep | 1.87, -$1.10, -$54 | none | none | 1.87, -$1.10, -$54 | no profit after costs with any allowed filter |
| MNQ | `noise_break` mult=1.0 | 1.21, $12.77, $75 | none | none | 1.21, $12.77, $75 | advanced |

### Stage C: exits, sizing and daily risk rules (screening data)

| Market | Setup | Filters | Chosen exit (plateau EV) | Chosen sizing | Eval pass in 39 days | Blown / timed out | Funded blown | Mean payout | EV | Result |
|---|---|---|---|---|---|---|---|---|---|---|
| MNQ | `noise_break` mult=1.0 | none | trailing stop 0.15 ADR ($155) | $400 risk, cap $1,350, reserve $0 | 40% | 52% / 8% | 98% | $489 | $94 | advanced to validation |

## 5. Finalists

**None passed.** The table below is the one candidate that reached validation. It is shown in full so the failure can be checked; it is NOT a winner.

### MNQ `noise_break` (mult=1.0): NOT A WINNER

- **Rules:** `noise_break` with mult=1.0; filters none; exit trailing stop 0.15 ADR; risk $400 per trade, daily profit cap $1,350, payout reserve $0.
- **Out of sample (validation data, walk-forward):** 490 trades at 1 contract, net $5,458; at evaluation size 490 trades (0.98 a day, average 2.7 contracts), net $15,030; at funded size net $15,030 (average 2.7 contracts). Last 12 months: $5,546 on 237 trades.

| FastPass simulation (validation trades) | Strict: floor keeps trailing (headline) | Generous: floor locks at the starting balance |
|---|---|---|
| **Evaluation pass % within 39 trading days** | **28%** (95% interval 26% to 30%) | 28% |
| Median trading days to pass | 24 | 24 |
| Blow rate / not passed by day 39 | 40% / 33% | 37% / 35% |
| Attempts that failed on an intraday dip to the floor | 40% | 37% |
| Funded survival over 60 days | 19% | 35% |
| Funded accounts with a payout / mean payouts per account | 44% / 0.52 | 45% / 0.73 |
| Mean payout per funded account (trader's 80%) | $626 | $868 |
| Average contracts, evaluation / funded | 2.7 / 2.7 | 2.7 / 2.7 |
| **EV per attempt at $99** | **$74** | $142 |

- **Zero-edge baseline (same trades, direction mirrored, same horizons):** passes 13%; the strategy is +14 points away from it (gate: +20).
- **Deflated Sharpe:** 0.000 with 570 lifetime trials (daily Sharpe 0.075, benchmark 0.251; gate 0.95). **PBO:** 0.32 over 16 exit variants (gate 0.50 or less).
- **Look-ahead check** (same trades when all later data, including other markets' data, is removed): passed.
- **Stress:** 2x slippage: $9,360 (ok); +$1 commission per round turn: $9,313 (ok); entries delayed one bar: $4,986 (ok); best 5% of trading days removed: -$12,635 (FAIL); same rules on MES: -$1,396 (FAIL); same rules on MYM: -$15,397 (FAIL); same rules on M2K: -$35,297 (FAIL). Overall: FAILED.
- With 120 trading days instead of 39 (information only): pass rate 44%.
- **Gates (strict reading):** 200+ trades: met; profit after costs: met; 60% pass in 39 days: NOT met; +20 points over zero edge: NOT met; Deflated Sharpe: NOT met; PBO: met; positive EV: met; 1 trade a day: NOT met; last 12 months profitable: met.

Removal tests (validation data, at evaluation size):

| Removed | Trades | Net | Trades / day | Eval pass | EV | Keep the component? |
|---|---|---|---|---|---|---|
| nothing (strategy as chosen in Stage C) | 620 | $12,686 | 1.24 | 23% | -$24 |  |
| trailing stop (stop and end-of-session exit only) | 442 | $8,091 | 0.89 | 10% | -$85 | yes: worse without it |
| daily risk rules (profit cap, daily stop, payout reserve) | 620 | $12,686 | 1.24 | 22% | -$30 | yes: worse without it |

LuxAlgo prop-firm-sim cross-check: not run: no finalist met the gates.

## 6. Near-misses (NOT winners)

**MNQ noise-area breakout (`noise_break`, mult 1.0, trailing stop 0.15 ADR, $400 risk per trade): NOT a winner.**

| What it had | What failed |
|---|---|
| Profit after costs out of sample: $5,458 at 1 contract, $15,030 at evaluation size | Evaluation pass rate 28% within 39 days (gate 60%). 40% of attempts failed on an intraday dip to the floor |
| 490 out-of-sample trades | Only 14 points above the zero-edge baseline (gate 20) |
| Last 12 months profitable ($5,547) | Deflated Sharpe 0.00 with 570 lifetime trials (gate 0.95) |
| PBO 0.32 (gate 0.50 or less) | Activity 0.98 trades a day (gate 1.0) |
| Look-ahead check passed; survives 2x slippage, +$1 commission and a 1-bar delay | Removing the best 5% of days turns $12,686 into a loss of $12,635: the profit comes from a few big days |
| EV per attempt +$74 | The same rules lose money on MES, MYM and M2K. Funded survival over 60 days is 19% |

Even with 120 days instead of 39 it passes only 44% of evaluations. The +$74 EV rests on a 28% pass rate and a 19% funded survival, and the trade-level t-statistic is 1.55. That is what one lucky survivor out of 201 tests looks like.

**MES machine-learning model (cross-market features, 30-minute horizon, deep): stopped at Stage B.** It beat random direction by 2.05 standard errors on screening data, but its edge before costs was $0.40 per trade at 1 contract and -$1.10 after commission. No filter made it profitable.

**MYM `xs_a2` (alpha101 #2):** lift z 2.19, the highest in Stage A, but no neighbour showed lift (the same alpha on other markets: z 0.6 at best), so it was not a plateau and did not advance. Its net expectancy was $1.27 per trade.

## 7. Which families showed any signal

Screening data, Stage A, before costs unless stated. "Both halves" = lift positive in the first and the second half of the screening period.

| Family | Setups run | Best z (market, setup) | z of 2+ | z of 1+ and both halves positive | Profitable after costs at 1 contract | Median z |
|---|---|---|---|---|---|---|
| 1. Cross-market | 37 | 1.65 (MNQ `x_spread_rev` win=60, z=2.5) | 0 | 5 | 3 | 0.29 |
| 2. Cross-sectional ranking | 41 | 2.19 (MYM `xs_a2` bar=15) | 1 | 4 | 5 | -0.18 |
| 3. Sessions | 40 | 1.80 (MCL `asia_fade` buf=0.05) | 0 | 3 | 8 | 0.17 |
| 4. Scheduled events | 0 | - | - | - | - | - |
| 5. Intraday momentum | 5 | 2.09 (MNQ `noise_break` mult=1.0) | 1 | 2 | 2 | -0.06 |
| 6. Regime switching | 20 | 1.28 (M2K `rs_daily` gate=er) | 0 | 1 | 3 | -0.09 |
| 8. Machine learning | 40 | 2.05 (MES `ml` fs=cross, h=30, model=deep) | 1 | 4 | 2 | 0.23 |
| 9. Kronos | 8 | 0.52 (M2K `kronos` h=6) | 0 | 0 | 0 | 0.16 |
| 10. Other documented effects | 10 | 0.48 (MES `periodicity` days=30) | 0 | 0 | 0 | -0.17 |

**Reading the table:** with 201 tests, about 5 should reach z 2 and about 32 should reach z 1 by chance. The run produced 3 and 20: fewer than chance. No family stands out from noise.

- **Intraday momentum (noise area):** the only family with a consistent sign. Lift was positive on MNQ (z 2.09) and MES (z 1.62), in both halves, and MNQ stayed profitable on validation data. But it loses on MYM and M2K, and its profit sits in a few large days. Weak signal, concentrated in Nasdaq.
- **Cross-market:** `x_conf_break` (follow a break that the other indices confirm) was positive on MNQ at both thresholds (z 1.61 and 1.04) with $4 to $7 net per trade. `x_spread_rev` showed lift on MNQ and MES (z 1.6) but under $1 net per trade: real direction, eaten by costs. Catch-up and leader setups showed nothing: at 1-minute bars the lead-lag is gone.
- **Sessions:** `asia_fade` on MCL was positive in both halves (z 1.8 and 1.17, $3 net per trade at the 0.05 buffer) but trades 0.96 times a day. Session handoffs showed nothing stable.
- **Machine learning:** lift on MES and MNQ of 1 to 2 standard errors, but $0 to $2 per trade before costs. The model finds direction that is too small to pay for a round turn.
- **Cross-sectional ranking, regime switching, periodicity, Kronos:** nothing. Kronos forecasts did not beat random direction on any index micro.
- **Event filter:** tried in Stage B on both survivors. Skipping CPI, jobs-report and FOMC days did not help either one.

## 8. Decisions made without Connor

All are listed in `docs/DECISIONS_NEEDED.md` under "Made during unattended run 2026-12-06" (items 32 to 56). The ones that shaped the result:

1. **Low-frequency ideas were dropped, not tested** (events, gaps, last half hour), because they cannot average 1 trade a day. This follows your instruction, but it means families 3, 4 and 5 were only partly tested.
2. **Two items on your list were not retested** because Round 1 closed them: the Globex range breakout/fade at the US open and first-30-predicts-last-30.
3. **Trial allocation:** 652 of the 677 were allocated by family; each Stage A survivor needed a fully paid run of 45 trials to start. ML got 130 (your cap: 150), Kronos 30. Only 247 were used because so little survived Stage A. The remaining 430 lifetime trials were not spent.
4. **Random baseline = same entry bars, random direction** (as in Round 1), not random entry times.
5. **Intraday dip rule:** equity at or below the floor fails (the stricter wording), and no generous reading relaxes it.
6. **Kronos weights and PyTorch were downloaded** (free, public) and run locally. No paid or LLM API was called.
7. **Stage A stop distance:** 0.25 ADR, or 0.10 ADR for the six minute-horizon ideas, fixed before any result.
8. **Nothing was added or changed after Stage A started.** The 3 setups with z of 2 or more were not re-tuned.

## 9. Recommended next steps

**Holdout:** no finalist qualifies for a holdout test. The holdout stays locked. (Your decision; my recommendation is to leave it closed.)

Two rounds, 372 Stage A tests, 570 trials, and nothing beats a coin flip by enough to pay costs and pass a 39-day evaluation. That is evidence, not bad luck. Options, in the order I would consider them:

1. **Decide whether the gates fit the firm's maths.** The zero-edge pass rate on this account is about 13% in 39 days. A 60% pass rate needs a large, steady edge at 1+ trades a day; nothing in 5 markets came close. If the gates stay, Round 3 needs a different kind of input, not more variants on 1-minute bars.
2. **Change the data, not the rules.** Every idea so far used 1-minute OHLCV. Order-flow data (trades with aggressor side, or top-of-book) is the main untested input and the only family the reference repos suggest that could not be built. This costs money: get a Databento estimate first ($9.07 of credits left).
3. **Allow a book of low-frequency setups.** Events, gaps and session trades could not be tested under a per-strategy 1-trade-a-day rule. If the activity gate applied to a combined book, those families open up.
4. **Do not chase the MNQ noise-area result.** Re-tuning it would be a tweak of a tested setup, and its profit comes from a few big days. If you want it looked at again, the honest route is to leave it untouched and see how it does on new data as time passes.
5. **Stop.** 430 lifetime trials are left. Spending them on more 1-minute-bar ideas has a low chance of success after two empty rounds.

No evaluation should be bought on the strength of anything in this report.
