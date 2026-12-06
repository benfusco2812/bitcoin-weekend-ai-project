# Analysis plan: weekend vs. weekday absolute Bitcoin returns

**Status:** descriptive plan approved with corrections on 2026-12-04.
**Implementation status:** not started. No analysis script has been written or run.
**Next gate:** user approval to write and run the script.

## 1. Research question

Among Bitcoin daily observations from **2021-01-01 through 2025-12-31 inclusive**, is the mean **absolute daily return** different on weekends versus weekdays?

This is a descriptive comparison. It does not estimate a causal effect and does not by itself establish a "weekend effect."

## 2. Data source and date semantics

- **Input:** `data/raw/bitcoin_daily_prices.csv` (read-only; never modified).
- **Upstream dataset:** Maketo, *Bitcoin Historical Prices and Returns by Month and Year*.
- **README:** <https://huggingface.co/datasets/Maketocom/bitcoin-historical-returns/blob/main/README.md> (accessed 2026-12-04).
- **UTC confirmation:** the Maketo README states that `date` is "the UTC day, as YYYY-MM-DD" and that "a day runs from 00:00 to 24:00 UTC." Therefore the date column is treated as the UTC closing date, as specified.
- **License/credit:** Maketo dataset is CC BY 4.0. Any published output should credit Maketo with a link to <https://maketo.com/bitcoin/historical-returns>.

## 3. Analysis window and unit of observation

- **Window:** `2021-01-01` to `2025-12-31`, both endpoints included.
- **Unit:** one row = one UTC day.
- **Expected coverage:** 1,826 calendar days. Based on the prior inspection, the raw file is a complete daily series, so 1,826 rows are expected after the date filter. This will be verified, not assumed.
- **No holiday adjustment:** Bitcoin trades continuously; Saturday and Sunday remain valid observations. Weekdays include public holidays.

## 4. Variables and units

| Variable | Role | Definition | Units |
|---|---|---|---|
| `date` | Time / grouping | UTC day, `YYYY-MM-DD` | Date |
| `change_pct` | Source outcome | Close versus previous day's close, in percent; empty on the first day | Percent (%) |
| `abs(change_pct)` | Analysis outcome | Absolute value of `change_pct` | Percent (%) |
| `weekend` | Group indicator | `date` is Saturday or Sunday (UTC) | Binary |
| `weekday` | Group indicator | `date` is Monday–Friday (UTC) | Binary |

The analysis outcome is the **absolute daily return**, `abs(change_pct)`. Its group mean is reported in **percent (%)**. The weekend-minus-weekday difference is reported in **percentage points (pp)**.

## 5. Group definitions

- **Weekend:** UTC date is Saturday or Sunday.
- **Weekday:** UTC date is Monday through Friday.
- **No other grouping:** no holiday calendar, no exchange-session adjustment, and no time-of-day analysis.

## 6. Primary estimand and reporting format

For each group, report:

- **n:** number of valid daily observations.
- **Mean absolute daily return:** arithmetic mean of `abs(change_pct)`, in **percent (%)**.

Primary comparison:

```text
difference = mean(abs(change_pct) | weekend) - mean(abs(change_pct) | weekday)
```

- The difference is reported in **percentage points (pp)**.
- A positive difference means the weekend mean absolute return is higher.
- Group means are reported to 4 decimal places in percent (%); the difference is reported to 4 decimal places in pp; counts are integers.

Planned table:

| Group | Definition | n | Mean absolute daily return (%) |
|---|---|---:|---:|
| Weekend | Saturday–Sunday, UTC | to be computed | to be computed |
| Weekday | Monday–Friday, UTC | to be computed | to be computed |
| Difference | Weekend minus weekday | — | to be computed (pp) |

Secondary descriptive context, if useful: median, standard deviation, minimum, maximum, and number of zero `change_pct` values per group. These do not change the primary estimand.

**No significance test is part of this plan.** No p-value, confidence interval, or causal interpretation will be reported unless a separate inferential plan is approved.

## 7. Sample-count validation

The script will run these checks before reporting the comparison:

1. **File integrity:** verify the SHA-256 of the raw file matches the inspected file (`e2a3c285...f1f724`). If it differs, stop and report.
2. **Schema:** verify the expected 7 columns and that every row has 7 fields.
3. **Date parsing:** parse all dates as `YYYY-MM-DD`; assert zero invalid dates.
4. **Duplicates:** assert zero duplicate dates in the full file and within the filtered range. If duplicates are found, stop and report rather than silently deduplicating.
5. **Filter accounting:** report rows before and after the date filter, with the reason "outside the requested 2021-01-01–2025-12-31 window."
6. **Coverage:** assert the filtered minimum date is `2021-01-01`, the maximum is `2025-12-31`, and every calendar day in between is present. If any dates are missing, list them and do not impute.
7. **Expected group counts:** if coverage is complete, expect **522 weekend** days and **1,304 weekday** days, summing to **1,826** filtered days. These are arithmetic expectations from the calendar; the script will compute and assert the actual values.
8. **Outcome validity:** count missing or non-numeric `change_pct` within the filtered window. The prior inspection found the only missing `change_pct` on `2010-07-17`, outside the window, so zero exclusions are expected. If any occur, exclude them from the outcome analysis, list their dates, and report counts before and after.
9. **Count reconciliation:** assert `n_weekend + n_weekday = n_filtered_valid`.
10. **Independent recomputation:** compute the group means twice (vectorized pandas and a plain loop) and assert agreement within `1e-9`.

If any validation fails, the script will stop and report the discrepancy instead of producing a comparison.

## 8. Exclusions and data-quality rules

- **Excluded:** rows outside `2021-01-01`–`2025-12-31`. Reason: requested date window.
- **Excluded:** rows with missing or non-numeric `change_pct`. Reason: outcome cannot be computed. Expected count within the window: zero.
- **Included:** zero `change_pct` values. Zero is a valid return.
- **Included:** extreme returns and outliers. No trimming, winsorizing, or outlier deletion.
- **No imputation** for missing dates or missing values.
- **No silent deduplication.** Duplicate dates, if any, are treated as a data-quality failure requiring a decision.
- **No other exclusions.**

Expected row flow, to be confirmed at runtime:

| Stage | Expected rows | Reason |
|---|---:|---|
| Raw data | 5,981 | prior inspection |
| After date filter | 1,826 | keep 2021-01-01–2025-12-31 only |
| After outcome validity | 1,826 | no missing `change_pct` expected in range |
| Final analyzed | 1,826 | all valid observations |

## 9. Reproducibility and outputs

- **Script (not yet written):** `src/my_analysis/weekend_weekday_abs_returns.py`
- **Output folder for this run:** `results/guided/`
- **Planned outputs:**
  - `results/guided/weekend_weekday_abs_returns.md` — human-readable results and validation log
  - `results/guided/weekend_weekday_abs_returns.json` — machine-readable summary
  - `results/guided/weekend_weekday_abs_returns.csv` — group-level statistics
  - `results/guided/weekend_weekday_abs_returns_filter_log.csv` — row counts before/after each filter
- **Randomness:** none; no seed required.
- **Traceability:** every number reported in the analysis will come from a file in `results/guided/`, and the generating script will be identified.

## 10. Interpretation limits

- The outcome is the mean absolute daily return, a measure of typical daily magnitude. It is not the same as signed return, standard deviation, or a formal volatility model.
- The comparison is descriptive. A difference in means does not establish that the weekend causes different returns.
- UTC date semantics are confirmed by the Maketo README. Any discrepancy between the local file and the upstream README version would need to be checked if the file is refreshed.
- The source data are Maketo's daily price record; exact exchange composition and aggregation are described by Maketo's methodology, not independently verified here.

## 11. Decision log

| Date | Decision | Reason |
|---|---|---|
| 2026-12-04 | Use 2021-01-01–2025-12-31 inclusive | User-specified analysis window |
| 2026-12-04 | Outcome is `abs(change_pct)` | User-specified outcome |
| 2026-12-04 | Group means reported in percent (%); difference reported in percentage points (pp) | User correction |
| 2026-12-04 | Treat `date` as UTC day | Maketo README confirms UTC day, 00:00–24:00 UTC |
| 2026-12-04 | Outputs go to `results/guided/` | User-specified output folder for this run |
| 2026-12-04 | Descriptive analysis only; no significance test | Scope approved by user |

## 12. Approval gate

No script has been written and no comparison has been run. The next step requires explicit approval to implement the script and execute the analysis.
