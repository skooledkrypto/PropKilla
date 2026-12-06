# DATA CHECKS (2026-12-05 run)

Written by `research/data_checks.py`. **Research days only:** the last 20% of each market's days (the holdout) is cut off before anything is computed, so no number here comes from holdout bars. The holdout was downloaded and stored with the rest (one file per market) and the roll-adjusted series was built over the whole file, which is mechanical and looks at no results.

## Summary

| Market | Research days | First day | Last research day | 1-minute bars | Median bars/day | Days with a full regular session | First session bar on time | Rolls | Bad-tick days | Days excluded | Holdout days (not read) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| MES | 1034 | 2021-12-01 | 2025-12-01 | 1,416,285 | 1380 | 96.3% | 99.8% | 16 | 0 | 38 | 259 |
| M2K | 1034 | 2021-12-01 | 2025-12-01 | 1,357,784 | 1332 | 96.3% | 99.8% | 16 | 1 | 39 | 259 |
| MYM | 1034 | 2021-12-01 | 2025-12-01 | 1,383,084 | 1356 | 96.2% | 99.8% | 16 | 1 | 39 | 259 |
| MCL | 1033 | 2021-12-01 | 2025-12-01 | 1,379,584 | 1358 | 95.1% | 100.0% | 48 | 1 | 1 | 258 |
| MNQ | 1034 | 2021-12-01 | 2025-12-01 | 1,416,775 | 1380 | 96.3% | 99.8% | 16 | 0 | 38 | 259 |

- Regular session used: 08:30 to 15:00 CT for the index micros, 08:00 to 13:30 CT for MCL (`config/instruments.yaml`).
- A day is excluded if it has fewer than 60% of the regular-session bars (exchange half days and outages), a hole of more than 30 minutes inside the regular session, or a bad tick (a one-bar jump of more than 0.5 of an average day's range that is 80% undone within 2 bars).
- Excluded days are removed before the screening/validation split, so the split is 50/50 of the good days.

## MES

- Lowest price in the back-adjusted series: 4378.25. Bars at or below zero: 0. Bars with zero volume: 0.
- Rolls: 16, spaced 91 to 98 calendar days apart (median 91).
- Roll days: 2021-12-13 (MESZ1 to MESH2), 2022-03-14 (MESH2 to MESM2), 2022-06-13 (MESM2 to MESU2), 2022-09-13 (MESU2 to MESZ2), 2022-12-13 (MESZ2 to MESH3), 2023-03-14 (MESH3 to MESM3), 2023-06-13 (MESM3 to MESU3), 2023-09-12 (MESU3 to MESZ3), 2023-12-12 (MESZ3 to MESH4), 2024-03-12 (MESH4 to MESM4), 2024-06-18 (MESM4 to MESU4), 2024-09-17 (MESU4 to MESZ4), 2024-12-17 (MESZ4 to MESH5), 2025-03-18 (MESH5 to MESM5), 2025-06-17 (MESM5 to MESU5), 2025-09-16 (MESU5 to MESZ5).
- Calendar trading days with no data: none.
- Excluded days (38):
  - 2022-01-17: fewer than 60% of regular-session bars (half day or outage)
  - 2022-02-21: fewer than 60% of regular-session bars (half day or outage)
  - 2022-05-30: fewer than 60% of regular-session bars (half day or outage)
  - 2022-06-20: fewer than 60% of regular-session bars (half day or outage)
  - 2022-07-04: fewer than 60% of regular-session bars (half day or outage)
  - 2022-09-05: fewer than 60% of regular-session bars (half day or outage)
  - 2022-11-24: fewer than 60% of regular-session bars (half day or outage)
  - 2022-11-25: fewer than 60% of regular-session bars (half day or outage)
  - 2023-01-16: fewer than 60% of regular-session bars (half day or outage)
  - 2023-02-20: fewer than 60% of regular-session bars (half day or outage)
  - 2023-04-07: fewer than 60% of regular-session bars (half day or outage)
  - 2023-05-29: fewer than 60% of regular-session bars (half day or outage)
  - 2023-06-19: fewer than 60% of regular-session bars (half day or outage)
  - 2023-07-03: fewer than 60% of regular-session bars (half day or outage)
  - 2023-07-04: fewer than 60% of regular-session bars (half day or outage)
  - 2023-09-04: fewer than 60% of regular-session bars (half day or outage)
  - 2023-11-23: fewer than 60% of regular-session bars (half day or outage)
  - 2023-11-24: fewer than 60% of regular-session bars (half day or outage)
  - 2024-01-15: fewer than 60% of regular-session bars (half day or outage)
  - 2024-02-19: fewer than 60% of regular-session bars (half day or outage)
  - 2024-05-27: fewer than 60% of regular-session bars (half day or outage)
  - 2024-06-19: fewer than 60% of regular-session bars (half day or outage)
  - 2024-07-03: fewer than 60% of regular-session bars (half day or outage)
  - 2024-07-04: fewer than 60% of regular-session bars (half day or outage)
  - 2024-09-02: fewer than 60% of regular-session bars (half day or outage)
  - 2024-11-28: fewer than 60% of regular-session bars (half day or outage)
  - 2024-11-29: fewer than 60% of regular-session bars (half day or outage)
  - 2024-12-24: fewer than 60% of regular-session bars (half day or outage)
  - 2025-01-09: fewer than 60% of regular-session bars (half day or outage)
  - 2025-01-20: fewer than 60% of regular-session bars (half day or outage)
  - 2025-02-17: fewer than 60% of regular-session bars (half day or outage)
  - 2025-05-26: fewer than 60% of regular-session bars (half day or outage)
  - 2025-06-19: fewer than 60% of regular-session bars (half day or outage)
  - 2025-07-03: fewer than 60% of regular-session bars (half day or outage)
  - 2025-07-04: fewer than 60% of regular-session bars (half day or outage)
  - 2025-09-01: fewer than 60% of regular-session bars (half day or outage)
  - 2025-11-27: fewer than 60% of regular-session bars (half day or outage)
  - 2025-11-28: fewer than 60% of regular-session bars (half day or outage)

## M2K

- Lowest price in the back-adjusted series: 1819.80. Bars at or below zero: 0. Bars with zero volume: 0.
- Rolls: 16, spaced 90 to 98 calendar days apart (median 91).
- Roll days: 2021-12-14 (M2KZ1 to M2KH2), 2022-03-14 (M2KH2 to M2KM2), 2022-06-13 (M2KM2 to M2KU2), 2022-09-13 (M2KU2 to M2KZ2), 2022-12-13 (M2KZ2 to M2KH3), 2023-03-14 (M2KH3 to M2KM3), 2023-06-13 (M2KM3 to M2KU3), 2023-09-12 (M2KU3 to M2KZ3), 2023-12-12 (M2KZ3 to M2KH4), 2024-03-12 (M2KH4 to M2KM4), 2024-06-18 (M2KM4 to M2KU4), 2024-09-17 (M2KU4 to M2KZ4), 2024-12-17 (M2KZ4 to M2KH5), 2025-03-18 (M2KH5 to M2KM5), 2025-06-17 (M2KM5 to M2KU5), 2025-09-16 (M2KU5 to M2KZ5).
- Calendar trading days with no data: none.
- Excluded days (39):
  - 2022-01-17: fewer than 60% of regular-session bars (half day or outage)
  - 2022-02-21: fewer than 60% of regular-session bars (half day or outage)
  - 2022-05-30: fewer than 60% of regular-session bars (half day or outage)
  - 2022-06-20: fewer than 60% of regular-session bars (half day or outage)
  - 2022-07-04: fewer than 60% of regular-session bars (half day or outage)
  - 2022-09-05: fewer than 60% of regular-session bars (half day or outage)
  - 2022-11-24: fewer than 60% of regular-session bars (half day or outage)
  - 2022-11-25: fewer than 60% of regular-session bars (half day or outage)
  - 2023-01-16: fewer than 60% of regular-session bars (half day or outage)
  - 2023-02-20: fewer than 60% of regular-session bars (half day or outage)
  - 2023-04-07: fewer than 60% of regular-session bars (half day or outage)
  - 2023-05-29: fewer than 60% of regular-session bars (half day or outage)
  - 2023-06-19: fewer than 60% of regular-session bars (half day or outage)
  - 2023-07-03: fewer than 60% of regular-session bars (half day or outage)
  - 2023-07-04: fewer than 60% of regular-session bars (half day or outage)
  - 2023-09-04: fewer than 60% of regular-session bars (half day or outage)
  - 2023-11-23: fewer than 60% of regular-session bars (half day or outage)
  - 2023-11-24: fewer than 60% of regular-session bars (half day or outage)
  - 2024-01-15: fewer than 60% of regular-session bars (half day or outage)
  - 2024-02-19: fewer than 60% of regular-session bars (half day or outage)
  - 2024-05-27: fewer than 60% of regular-session bars (half day or outage)
  - 2024-06-19: fewer than 60% of regular-session bars (half day or outage)
  - 2024-07-03: fewer than 60% of regular-session bars (half day or outage)
  - 2024-07-04: fewer than 60% of regular-session bars (half day or outage)
  - 2024-09-02: fewer than 60% of regular-session bars (half day or outage)
  - 2024-11-28: fewer than 60% of regular-session bars (half day or outage)
  - 2024-11-29: fewer than 60% of regular-session bars (half day or outage)
  - 2024-12-24: fewer than 60% of regular-session bars (half day or outage)
  - 2025-01-09: fewer than 60% of regular-session bars (half day or outage)
  - 2025-01-20: fewer than 60% of regular-session bars (half day or outage)
  - 2025-02-17: fewer than 60% of regular-session bars (half day or outage)
  - 2025-04-07: bad tick (large one-bar jump undone within 2 bars)
  - 2025-05-26: fewer than 60% of regular-session bars (half day or outage)
  - 2025-06-19: fewer than 60% of regular-session bars (half day or outage)
  - 2025-07-03: fewer than 60% of regular-session bars (half day or outage)
  - 2025-07-04: fewer than 60% of regular-session bars (half day or outage)
  - 2025-09-01: fewer than 60% of regular-session bars (half day or outage)
  - 2025-11-27: fewer than 60% of regular-session bars (half day or outage)
  - 2025-11-28: fewer than 60% of regular-session bars (half day or outage)

## MYM

- Lowest price in the back-adjusted series: 34348.00. Bars at or below zero: 0. Bars with zero volume: 0.
- Rolls: 16, spaced 91 to 98 calendar days apart (median 91).
- Roll days: 2021-12-13 (MYMZ1 to MYMH2), 2022-03-14 (MYMH2 to MYMM2), 2022-06-13 (MYMM2 to MYMU2), 2022-09-12 (MYMU2 to MYMZ2), 2022-12-13 (MYMZ2 to MYMH3), 2023-03-14 (MYMH3 to MYMM3), 2023-06-13 (MYMM3 to MYMU3), 2023-09-12 (MYMU3 to MYMZ3), 2023-12-12 (MYMZ3 to MYMH4), 2024-03-12 (MYMH4 to MYMM4), 2024-06-18 (MYMM4 to MYMU4), 2024-09-17 (MYMU4 to MYMZ4), 2024-12-17 (MYMZ4 to MYMH5), 2025-03-18 (MYMH5 to MYMM5), 2025-06-17 (MYMM5 to MYMU5), 2025-09-16 (MYMU5 to MYMZ5).
- Calendar trading days with no data: none.
- Excluded days (39):
  - 2022-01-17: fewer than 60% of regular-session bars (half day or outage)
  - 2022-02-21: fewer than 60% of regular-session bars (half day or outage)
  - 2022-05-30: fewer than 60% of regular-session bars (half day or outage)
  - 2022-06-20: fewer than 60% of regular-session bars (half day or outage)
  - 2022-07-04: fewer than 60% of regular-session bars (half day or outage)
  - 2022-09-05: fewer than 60% of regular-session bars (half day or outage)
  - 2022-11-24: fewer than 60% of regular-session bars (half day or outage)
  - 2022-11-25: fewer than 60% of regular-session bars (half day or outage)
  - 2023-01-16: fewer than 60% of regular-session bars (half day or outage)
  - 2023-02-20: fewer than 60% of regular-session bars (half day or outage)
  - 2023-04-07: fewer than 60% of regular-session bars (half day or outage)
  - 2023-05-29: fewer than 60% of regular-session bars (half day or outage)
  - 2023-06-19: fewer than 60% of regular-session bars (half day or outage)
  - 2023-07-03: fewer than 60% of regular-session bars (half day or outage)
  - 2023-07-04: fewer than 60% of regular-session bars (half day or outage)
  - 2023-09-04: fewer than 60% of regular-session bars (half day or outage)
  - 2023-11-23: fewer than 60% of regular-session bars (half day or outage)
  - 2023-11-24: fewer than 60% of regular-session bars (half day or outage)
  - 2024-01-15: fewer than 60% of regular-session bars (half day or outage)
  - 2024-02-19: fewer than 60% of regular-session bars (half day or outage)
  - 2024-05-27: fewer than 60% of regular-session bars (half day or outage)
  - 2024-06-19: fewer than 60% of regular-session bars (half day or outage)
  - 2024-07-03: fewer than 60% of regular-session bars (half day or outage)
  - 2024-07-04: fewer than 60% of regular-session bars (half day or outage)
  - 2024-09-02: fewer than 60% of regular-session bars (half day or outage)
  - 2024-11-28: fewer than 60% of regular-session bars (half day or outage)
  - 2024-11-29: fewer than 60% of regular-session bars (half day or outage)
  - 2024-12-24: fewer than 60% of regular-session bars (half day or outage)
  - 2025-01-09: fewer than 60% of regular-session bars (half day or outage)
  - 2025-01-20: fewer than 60% of regular-session bars (half day or outage)
  - 2025-02-17: fewer than 60% of regular-session bars (half day or outage)
  - 2025-04-07: bad tick (large one-bar jump undone within 2 bars)
  - 2025-05-26: fewer than 60% of regular-session bars (half day or outage)
  - 2025-06-19: fewer than 60% of regular-session bars (half day or outage)
  - 2025-07-03: fewer than 60% of regular-session bars (half day or outage)
  - 2025-07-04: fewer than 60% of regular-session bars (half day or outage)
  - 2025-09-01: fewer than 60% of regular-session bars (half day or outage)
  - 2025-11-27: fewer than 60% of regular-session bars (half day or outage)
  - 2025-11-28: fewer than 60% of regular-session bars (half day or outage)

## MCL

- Lowest price in the back-adjusted series: 13.05. Bars at or below zero: 0. Bars with zero volume: 0.
- Rolls: 48, spaced 28 to 34 calendar days apart (median 30).
- Roll days: 2021-12-14 (MCLF2 to MCLG2), 2022-01-14 (MCLG2 to MCLH2), 2022-02-15 (MCLH2 to MCLJ2), 2022-03-16 (MCLJ2 to MCLK2), 2022-04-13 (MCLK2 to MCLM2), 2022-05-16 (MCLM2 to MCLN2), 2022-06-14 (MCLN2 to MCLQ2), 2022-07-14 (MCLQ2 to MCLU2), 2022-08-16 (MCLU2 to MCLV2), 2022-09-14 (MCLV2 to MCLX2), 2022-10-14 (MCLX2 to MCLZ2), 2022-11-15 (MCLZ2 to MCLF3), 2022-12-14 (MCLF3 to MCLG3), 2023-01-16 (MCLG3 to MCLH3), 2023-02-14 (MCLH3 to MCLJ3), 2023-03-15 (MCLJ3 to MCLK3), 2023-04-14 (MCLK3 to MCLM3), 2023-05-16 (MCLM3 to MCLN3), 2023-06-13 (MCLN3 to MCLQ3), 2023-07-14 (MCLQ3 to MCLU3), 2023-08-16 (MCLU3 to MCLV3), 2023-09-14 (MCLV3 to MCLX3), 2023-10-16 (MCLX3 to MCLZ3), 2023-11-14 (MCLZ3 to MCLF4), 2023-12-13 (MCLF4 to MCLG4), 2024-01-16 (MCLG4 to MCLH4), 2024-02-13 (MCLH4 to MCLJ4), 2024-03-14 (MCLJ4 to MCLK4), 2024-04-16 (MCLK4 to MCLM4), 2024-05-15 (MCLM4 to MCLN4), 2024-06-13 (MCLN4 to MCLQ4), 2024-07-16 (MCLQ4 to MCLU4), 2024-08-14 (MCLU4 to MCLV4), 2024-09-16 (MCLV4 to MCLX4), 2024-10-16 (MCLX4 to MCLZ4), 2024-11-14 (MCLZ4 to MCLF5), 2024-12-13 (MCLF5 to MCLG5), 2025-01-14 (MCLG5 to MCLH5), 2025-02-14 (MCLH5 to MCLJ5), 2025-03-14 (MCLJ5 to MCLK5), 2025-04-15 (MCLK5 to MCLM5), 2025-05-14 (MCLM5 to MCLN5), 2025-06-13 (MCLN5 to MCLQ5), 2025-07-16 (MCLQ5 to MCLU5), 2025-08-14 (MCLU5 to MCLV5), 2025-09-16 (MCLV5 to MCLX5), 2025-10-15 (MCLX5 to MCLZ5), 2025-11-14 (MCLZ5 to MCLF6).
- Calendar trading days with no data: none.
- Excluded days (1):
  - 2025-04-07: bad tick (large one-bar jump undone within 2 bars)

## MNQ

- Lowest price in the back-adjusted series: 14093.00. Bars at or below zero: 0. Bars with zero volume: 0.
- Rolls: 16, spaced 91 to 98 calendar days apart (median 91).
- Roll days: 2021-12-13 (MNQZ1 to MNQH2), 2022-03-15 (MNQH2 to MNQM2), 2022-06-14 (MNQM2 to MNQU2), 2022-09-13 (MNQU2 to MNQZ2), 2022-12-13 (MNQZ2 to MNQH3), 2023-03-14 (MNQH3 to MNQM3), 2023-06-13 (MNQM3 to MNQU3), 2023-09-12 (MNQU3 to MNQZ3), 2023-12-12 (MNQZ3 to MNQH4), 2024-03-12 (MNQH4 to MNQM4), 2024-06-18 (MNQM4 to MNQU4), 2024-09-17 (MNQU4 to MNQZ4), 2024-12-17 (MNQZ4 to MNQH5), 2025-03-18 (MNQH5 to MNQM5), 2025-06-17 (MNQM5 to MNQU5), 2025-09-16 (MNQU5 to MNQZ5).
- Calendar trading days with no data: none.
- Excluded days (38):
  - 2022-01-17: fewer than 60% of regular-session bars (half day or outage)
  - 2022-02-21: fewer than 60% of regular-session bars (half day or outage)
  - 2022-05-30: fewer than 60% of regular-session bars (half day or outage)
  - 2022-06-20: fewer than 60% of regular-session bars (half day or outage)
  - 2022-07-04: fewer than 60% of regular-session bars (half day or outage)
  - 2022-09-05: fewer than 60% of regular-session bars (half day or outage)
  - 2022-11-24: fewer than 60% of regular-session bars (half day or outage)
  - 2022-11-25: fewer than 60% of regular-session bars (half day or outage)
  - 2023-01-16: fewer than 60% of regular-session bars (half day or outage)
  - 2023-02-20: fewer than 60% of regular-session bars (half day or outage)
  - 2023-04-07: fewer than 60% of regular-session bars (half day or outage)
  - 2023-05-29: fewer than 60% of regular-session bars (half day or outage)
  - 2023-06-19: fewer than 60% of regular-session bars (half day or outage)
  - 2023-07-03: fewer than 60% of regular-session bars (half day or outage)
  - 2023-07-04: fewer than 60% of regular-session bars (half day or outage)
  - 2023-09-04: fewer than 60% of regular-session bars (half day or outage)
  - 2023-11-23: fewer than 60% of regular-session bars (half day or outage)
  - 2023-11-24: fewer than 60% of regular-session bars (half day or outage)
  - 2024-01-15: fewer than 60% of regular-session bars (half day or outage)
  - 2024-02-19: fewer than 60% of regular-session bars (half day or outage)
  - 2024-05-27: fewer than 60% of regular-session bars (half day or outage)
  - 2024-06-19: fewer than 60% of regular-session bars (half day or outage)
  - 2024-07-03: fewer than 60% of regular-session bars (half day or outage)
  - 2024-07-04: fewer than 60% of regular-session bars (half day or outage)
  - 2024-09-02: fewer than 60% of regular-session bars (half day or outage)
  - 2024-11-28: fewer than 60% of regular-session bars (half day or outage)
  - 2024-11-29: fewer than 60% of regular-session bars (half day or outage)
  - 2024-12-24: fewer than 60% of regular-session bars (half day or outage)
  - 2025-01-09: fewer than 60% of regular-session bars (half day or outage)
  - 2025-01-20: fewer than 60% of regular-session bars (half day or outage)
  - 2025-02-17: fewer than 60% of regular-session bars (half day or outage)
  - 2025-05-26: fewer than 60% of regular-session bars (half day or outage)
  - 2025-06-19: fewer than 60% of regular-session bars (half day or outage)
  - 2025-07-03: fewer than 60% of regular-session bars (half day or outage)
  - 2025-07-04: fewer than 60% of regular-session bars (half day or outage)
  - 2025-09-01: fewer than 60% of regular-session bars (half day or outage)
  - 2025-11-27: fewer than 60% of regular-session bars (half day or outage)
  - 2025-11-28: fewer than 60% of regular-session bars (half day or outage)

## Noise check: stop size against 1-minute noise and the risk caps (screening days only)

Connor's rule: exclude MNQ only if completely infeasible, for example if the median 1-minute bar range or typical slippage means a $400 stop is hit by noise on most trades. The same table is shown for every market.

| Market | Median 1-minute range (1 contract) | Median ADR (1 contract) | Round-turn cost (1 contract) | Stop (ADR) | Median stop (1 contract) | Stop in median 1-minute ranges | Cost as share of stop | Days tradable at $200 / $300 / $400 | Median contracts at $200 / $300 / $400 |
|---|---|---|---|---|---|---|---|---|---|
| MES | $12.50 | $299 | $4.00 | 0.15 | $45 | 4x | 8.9% | 100% / 100% / 100% | 4 / 6 / 8 |
| MES | $12.50 | $299 | $4.00 | 0.25 | $75 | 6x | 5.3% | 100% / 100% / 100% | 2 / 3 / 5 |
| MES | $12.50 | $299 | $4.00 | 0.35 | $105 | 8x | 3.8% | 100% / 100% / 100% | 1 / 2 / 3 |
| M2K | $6.50 | $178 | $2.50 | 0.15 | $26 | 4x | 9.4% | 100% / 100% / 100% | 7 / 10 / 14 |
| M2K | $6.50 | $178 | $2.50 | 0.25 | $44 | 7x | 5.6% | 100% / 100% / 100% | 4 / 6 / 8 |
| M2K | $6.50 | $178 | $2.50 | 0.35 | $62 | 10x | 4.0% | 100% / 100% / 100% | 3 / 4 / 6 |
| MYM | $8.00 | $216 | $2.50 | 0.15 | $32 | 4x | 7.7% | 100% / 100% / 100% | 5 / 8 / 11 |
| MYM | $8.00 | $216 | $2.50 | 0.25 | $54 | 7x | 4.6% | 100% / 100% / 100% | 3 / 5 / 7 |
| MYM | $8.00 | $216 | $2.50 | 0.35 | $76 | 9x | 3.3% | 100% / 100% / 100% | 2 / 3 / 5 |
| MCL | $10.00 | $225 | $3.50 | 0.15 | $34 | 3x | 10.3% | 100% / 100% / 100% | 5 / 8 / 10 |
| MCL | $10.00 | $225 | $3.50 | 0.25 | $56 | 6x | 6.2% | 100% / 100% / 100% | 3 / 5 / 6 |
| MCL | $10.00 | $225 | $3.50 | 0.35 | $79 | 8x | 4.4% | 100% / 100% / 100% | 2 / 3 / 4 |
| MNQ | $20.00 | $496 | $2.50 | 0.15 | $74 | 4x | 3.4% | 100% / 100% / 100% | 2 / 3 / 5 |
| MNQ | $20.00 | $496 | $2.50 | 0.25 | $124 | 6x | 2.0% | 92% / 100% / 100% | 1 / 2 / 3 |
| MNQ | $20.00 | $496 | $2.50 | 0.35 | $174 | 9x | 1.4% | 68% / 99% / 100% | 1 / 1 / 2 |

"Days tradable" = days on which one contract's stop-out (stop + slippage + commission) fits inside the cap. The infeasibility test: at the middle stop (0.25 ADR), fewer than half of days tradable at $400, or a stop smaller than 3 median 1-minute ranges.

- **MES: feasible.**
- **M2K: feasible.**
- **MYM: feasible.**
- **MCL: feasible.**
- **MNQ: feasible.**
