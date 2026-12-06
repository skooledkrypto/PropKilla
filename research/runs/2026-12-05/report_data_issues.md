**Data issues:**

- **Roll bug, fixed.** On the 5-year files the continuous series stopped rolling after the December 2025 contract (one-digit contract years were read as 2016 and 2017 instead of 2026 and 2027). Fixed, with a regression test, and the series was rebuilt from the stored contracts with no new download. The index micros now show 20 rolls over 5 years and MCL 60, as expected. The affected stretch was inside the holdout period.
- **Excluded days.** 38 or 39 research days per index micro, almost all exchange half days (fewer than 60% of the regular-session bars), and 1 for MCL. They are listed in `docs/DATA_CHECKS_2026-12-05.md`.
- **2025-04-07** was excluded on M2K, MYM and MCL by the bad-tick rule. It was a real news whipsaw, not bad data; the rule was applied as written. It stays in for MES and MNQ.
- **No missing trading days, no zero or negative prices** after back-adjustment (lowest MCL price 13.05), and the first regular-session bar is on time on 99.8% of days or more.
- Databento flagged a few Sunday-evening sessions as "degraded" quality (2021-12-05, 2022-01-02, 2022-11-06 and others it did not list). They were not excluded: the checks above found nothing wrong on research days.
- MCL has 516 screening and 516 validation days against 498 for the index micros, because its half days are kept.
