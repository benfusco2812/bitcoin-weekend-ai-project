"""Autonomous weekend vs. weekday comparison of absolute Bitcoin daily returns.

Inputs (only these are read):
    plan.md
    data/raw/bitcoin_daily_prices.csv

Outputs:
    results/autonomous/

Run from the repository root:
    uv run python src/my_analysis/weekend_weekday_autonomous.py

The comparison is descriptive: no significance test and no causal claim.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "plan.md"
RAW = ROOT / "data" / "raw" / "bitcoin_daily_prices.csv"
OUT_DIR = ROOT / "results" / "autonomous"

EXPECTED_COLUMNS = [
    "date",
    "open_usd",
    "high_usd",
    "low_usd",
    "close_usd",
    "change_pct",
    "source_url",
]
RAW_SHA256_ABBREVIATED = "e2a3c285...f1f724"
RAW_SHA256_PREFIX = "e2a3c285"
RAW_SHA256_SUFFIX = "f1f724"

START = pd.Timestamp("2021-01-01")
END = pd.Timestamp("2025-12-31")
EXPECTED_DAYS = 1_826
EXPECTED_WEEKEND_DAYS = 522
EXPECTED_WEEKDAY_DAYS = 1_304

README_URL = (
    "https://huggingface.co/datasets/Maketocom/"
    "bitcoin-historical-returns/blob/main/README.md"
)
SOURCE_URL = "https://maketo.com/bitcoin/historical-returns"

IMPLEMENTATION_DECISIONS = [
    "Implemented the plan parameters directly instead of parsing plan.md prose at runtime, to avoid brittle text parsing.",
    "plan.md gives only an abbreviated raw-file SHA-256 (e2a3c285...f1f724); I checked the current file's prefix and suffix and recorded its full SHA-256.",
    "Used pandas for parsing and grouping plus a separate math.fsum loop for an independent mean check, as required by plan.md.",
    "Used Series.dt.day_of_week rather than the deprecated Series.dt.dayofweek to avoid a pandas 4 compatibility warning.",
    "Applied only the plan's exclusions: rows outside the date window and missing/non-numeric change_pct. Zeros and outliers were retained.",
    "Overrode plan.md's results/guided/ output folder to results/autonomous/ as requested for this run.",
    "Computed the weekend-minus-weekday difference from unrounded group means; displayed means and the difference to 4 decimal places.",
    "Included optional secondary descriptives (median, SD, min, max, zero counts) permitted by plan.md; these do not change the primary estimand.",
    "If any validation check fails, the script writes a validation-failure report and does not produce a comparison.",
    "Did not run a significance test and do not draw causal conclusions, in line with plan.md.",
]


class ValidationError(RuntimeError):
    """Raised when a pre-specified validation check fails."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_inputs() -> tuple[pd.DataFrame, list[list[str]], list[str], str, str]:
    """Read and validate the two allowed inputs."""
    plan_bytes = PLAN.read_bytes()
    plan_sha256 = hashlib.sha256(plan_bytes).hexdigest()

    raw_bytes = RAW.read_bytes()
    raw_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    abbreviated_match = raw_sha256.startswith(
        RAW_SHA256_PREFIX
    ) and raw_sha256.endswith(RAW_SHA256_SUFFIX)
    if not abbreviated_match:
        raise ValidationError(
            "Raw file SHA-256 does not match the abbreviated hash in plan.md.",
            {
                "expected_abbreviated": RAW_SHA256_ABBREVIATED,
                "actual_full_sha256": raw_sha256,
            },
        )

    with RAW.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration as exc:
            raise ValidationError("Raw CSV is empty; no header found.") from exc
        raw_rows = list(reader)

    header = [field.strip() for field in header]
    if header != EXPECTED_COLUMNS:
        raise ValidationError(
            "Unexpected raw CSV header.",
            {"expected": EXPECTED_COLUMNS, "actual": header},
        )

    bad_width = [
        {"line_number": i + 2, "field_count": len(row)}
        for i, row in enumerate(raw_rows)
        if len(row) != len(EXPECTED_COLUMNS)
    ]
    if bad_width:
        raise ValidationError(
            "Some raw CSV rows do not have the expected number of fields.",
            {
                "expected_field_count": len(EXPECTED_COLUMNS),
                "n_bad_rows": len(bad_width),
                "bad_rows_first_20": bad_width[:20],
            },
        )

    df = pd.read_csv(RAW, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [column.strip() for column in df.columns]
    if list(df.columns) != EXPECTED_COLUMNS:
        raise ValidationError(
            "pandas header does not match the expected schema.",
            {"expected": EXPECTED_COLUMNS, "actual": list(df.columns)},
        )
    if len(df) != len(raw_rows):
        raise ValidationError(
            "pandas and the csv reader disagree on the number of data rows.",
            {"pandas_rows": int(len(df)), "csv_reader_rows": len(raw_rows)},
        )

    return df, raw_rows, header, raw_sha256, plan_sha256


def describe(values: pd.Series) -> dict[str, Any]:
    """Descriptive statistics for one group's absolute returns."""
    return {
        "n": int(len(values)),
        "mean_abs_daily_return_pct": round(float(values.mean()), 4),
        "median_abs_daily_return_pct": round(float(values.median()), 4),
        "sd_abs_daily_return_pct": round(float(values.std(ddof=1)), 4),
        "min_abs_daily_return_pct": round(float(values.min()), 4),
        "max_abs_daily_return_pct": round(float(values.max()), 4),
        "n_zero_change_pct": int((values == 0).sum()),
    }


def analyze() -> dict[str, Any]:
    """Run the plan's validation checks and descriptive comparison."""
    df, raw_rows, header, raw_sha256, plan_sha256 = read_inputs()
    n_raw = len(df)

    # --- Dates ---------------------------------------------------------
    date_raw = df["date"].str.strip()
    dates = pd.to_datetime(date_raw, format="%Y-%m-%d", errors="coerce")
    invalid_dates = date_raw[dates.isna()].tolist()
    if invalid_dates:
        raise ValidationError(
            "Some dates are not valid YYYY-MM-DD values.",
            {"n_invalid_dates": len(invalid_dates), "invalid_dates": invalid_dates[:20]},
        )

    full_duplicates = dates.duplicated(keep=False)
    if full_duplicates.any():
        counts = dates[full_duplicates].value_counts().sort_index()
        raise ValidationError(
            "Duplicate dates found in the raw file; refusing to deduplicate silently.",
            {
                "n_duplicate_rows_beyond_first": int(dates.duplicated().sum()),
                "duplicate_dates": [
                    {"date": day.strftime("%Y-%m-%d"), "count": int(count)}
                    for day, count in counts.items()
                ],
            },
        )

    # --- Date-window filter -------------------------------------------
    in_window = (dates >= START) & (dates <= END)
    filtered = df.loc[in_window].copy()
    filtered_dates = dates.loc[in_window].copy()
    n_filtered = len(filtered)

    if n_filtered == 0:
        raise ValidationError(
            "No rows fall inside the requested analysis window.",
            {"start": START.strftime("%Y-%m-%d"), "end": END.strftime("%Y-%m-%d")},
        )

    filter_log: list[dict[str, Any]] = [
        {
            "stage": "Raw data",
            "rows_before": n_raw,
            "rows_after": n_raw,
            "rows_excluded": 0,
            "reason": "All data rows read from the raw CSV",
        },
        {
            "stage": "Date window",
            "rows_before": n_raw,
            "rows_after": n_filtered,
            "rows_excluded": n_raw - n_filtered,
            "reason": "Keep 2021-01-01 through 2025-12-31 inclusive",
        },
    ]

    if filtered_dates.duplicated().any():
        counts = filtered_dates[filtered_dates.duplicated(keep=False)].value_counts()
        raise ValidationError(
            "Duplicate dates found inside the analysis window.",
            {
                "duplicate_dates": [
                    {"date": day.strftime("%Y-%m-%d"), "count": int(count)}
                    for day, count in counts.items()
                ]
            },
        )

    # --- Calendar coverage --------------------------------------------
    expected_dates = pd.date_range(START, END, freq="D")
    missing_dates = expected_dates.difference(pd.DatetimeIndex(filtered_dates))
    if len(missing_dates) > 0:
        raise ValidationError(
            "Calendar dates are missing inside the analysis window.",
            {
                "n_missing_dates": int(len(missing_dates)),
                "missing_dates": [
                    day.strftime("%Y-%m-%d") for day in missing_dates[:50]
                ],
            },
        )

    observed_min = filtered_dates.min()
    observed_max = filtered_dates.max()
    if observed_min != START or observed_max != END:
        raise ValidationError(
            "Filtered date range does not match the requested window.",
            {
                "expected_start": START.strftime("%Y-%m-%d"),
                "expected_end": END.strftime("%Y-%m-%d"),
                "observed_start": observed_min.strftime("%Y-%m-%d"),
                "observed_end": observed_max.strftime("%Y-%m-%d"),
            },
        )

    if n_filtered != EXPECTED_DAYS:
        raise ValidationError(
            "Filtered row count does not match the expected number of calendar days.",
            {"expected_rows": EXPECTED_DAYS, "actual_rows": n_filtered},
        )

    # --- Group day counts before outcome exclusions --------------------
    is_weekend_day = filtered_dates.dt.day_of_week >= 5
    weekend_days = int(is_weekend_day.sum())
    weekday_days = int((~is_weekend_day).sum())
    if (
        weekend_days != EXPECTED_WEEKEND_DAYS
        or weekday_days != EXPECTED_WEEKDAY_DAYS
    ):
        raise ValidationError(
            "Weekend/weekday day counts do not match calendar expectations.",
            {
                "expected_weekend_days": EXPECTED_WEEKEND_DAYS,
                "expected_weekday_days": EXPECTED_WEEKDAY_DAYS,
                "actual_weekend_days": weekend_days,
                "actual_weekday_days": weekday_days,
            },
        )

    # --- Outcome validity ---------------------------------------------
    change_raw = filtered["change_pct"].str.strip()
    change_numeric = pd.to_numeric(change_raw.replace("", pd.NA), errors="coerce")
    missing_mask = change_numeric.isna()

    excluded_rows = [
        {
            "date": row.date,
            "raw_change_pct": row.change_pct,
            "reason": "missing" if row.change_pct.strip() == "" else "non-numeric",
        }
        for row in filtered.loc[
            missing_mask, ["date", "change_pct"]
        ].itertuples(index=False)
    ]

    valid = filtered.loc[~missing_mask].copy()
    valid_change = change_numeric.loc[~missing_mask].abs()
    valid_dates = filtered_dates.loc[~missing_mask]
    n_valid = len(valid)

    filter_log.append(
        {
            "stage": "Outcome validity",
            "rows_before": n_filtered,
            "rows_after": n_valid,
            "rows_excluded": n_filtered - n_valid,
            "reason": "Exclude missing or non-numeric change_pct",
        }
    )
    filter_log.append(
        {
            "stage": "Final analysis sample",
            "rows_before": n_valid,
            "rows_after": n_valid,
            "rows_excluded": 0,
            "reason": "Valid daily observations in the analysis window",
        }
    )

    if n_valid == 0:
        raise ValidationError(
            "No valid change_pct observations remain after exclusions.",
            {"n_filtered": n_filtered, "n_valid": n_valid},
        )

    # --- Group statistics ---------------------------------------------
    valid_is_weekend = valid_dates.dt.day_of_week >= 5
    weekend_values = valid_change.loc[valid_is_weekend]
    weekday_values = valid_change.loc[~valid_is_weekend]

    n_weekend = int(len(weekend_values))
    n_weekday = int(len(weekday_values))
    if n_weekend + n_weekday != n_valid:
        raise ValidationError(
            "Group counts do not sum to the valid analysis sample.",
            {
                "n_weekend": n_weekend,
                "n_weekday": n_weekday,
                "n_valid": n_valid,
            },
        )
    if n_weekend == 0 or n_weekday == 0:
        raise ValidationError(
            "At least one group is empty.",
            {"n_weekend": n_weekend, "n_weekday": n_weekday},
        )

    weekend_stats = describe(weekend_values)
    weekday_stats = describe(weekday_values)

    mean_weekend = float(weekend_values.mean())
    mean_weekday = float(weekday_values.mean())
    difference_pp = mean_weekend - mean_weekday

    # Independent recomputation with a plain loop and math.fsum.
    mean_weekend_loop = (
        math.fsum(float(value) for value in weekend_values.tolist()) / n_weekend
    )
    mean_weekday_loop = (
        math.fsum(float(value) for value in weekday_values.tolist()) / n_weekday
    )
    diff_weekend = abs(mean_weekend - mean_weekend_loop)
    diff_weekday = abs(mean_weekday - mean_weekday_loop)
    max_recompute_diff = max(diff_weekend, diff_weekday)
    if max_recompute_diff > 1e-9:
        raise ValidationError(
            "Independent mean recomputation did not agree within 1e-9.",
            {
                "max_abs_difference": max_recompute_diff,
                "weekend_difference": diff_weekend,
                "weekday_difference": diff_weekday,
            },
        )

    return {
        "status": "ok",
        "metadata": {
            "generated_at_utc": utc_timestamp(),
            "script": "src/my_analysis/weekend_weekday_autonomous.py",
            "inputs": ["plan.md", "data/raw/bitcoin_daily_prices.csv"],
            "plan_sha256": plan_sha256,
            "raw_file": "data/raw/bitcoin_daily_prices.csv",
            "raw_sha256": raw_sha256,
            "raw_sha256_expected_abbreviated": RAW_SHA256_ABBREVIATED,
            "raw_sha256_abbreviated_match": True,
            "analysis_window_start": START.strftime("%Y-%m-%d"),
            "analysis_window_end": END.strftime("%Y-%m-%d"),
            "date_semantics": "UTC day, as confirmed by the Maketo README",
            "readme_url": README_URL,
            "source_credit_url": SOURCE_URL,
            "outcome": "abs(change_pct)",
            "outcome_unit": "percent (%)",
            "difference_unit": "percentage points (pp)",
            "analysis_type": "descriptive; no significance test",
            "random_seed": None,
            "implementation_decisions": IMPLEMENTATION_DECISIONS,
        },
        "validation": {
            "sha256_abbreviated_match": True,
            "sha256_expected_abbreviated": RAW_SHA256_ABBREVIATED,
            "sha256_actual_full": raw_sha256,
            "header": header,
            "n_raw_rows": n_raw,
            "n_csv_reader_rows": len(raw_rows),
            "n_invalid_dates": 0,
            "n_duplicate_dates_full_file": 0,
            "n_duplicate_dates_filtered": 0,
            "n_missing_calendar_dates": 0,
            "coverage_start": observed_min.strftime("%Y-%m-%d"),
            "coverage_end": observed_max.strftime("%Y-%m-%d"),
            "expected_calendar_days": EXPECTED_DAYS,
            "n_filtered": n_filtered,
            "weekend_days": weekend_days,
            "weekday_days": weekday_days,
            "n_valid": n_valid,
            "n_excluded_missing_or_invalid_change_pct": n_filtered - n_valid,
            "excluded_rows": excluded_rows,
            "n_weekend": n_weekend,
            "n_weekday": n_weekday,
            "group_counts_sum_to_valid": n_weekend + n_weekday == n_valid,
            "independent_recomputation_max_abs_diff": max_recompute_diff,
        },
        "filter_log": filter_log,
        "results": {
            "weekend": weekend_stats,
            "weekday": weekday_stats,
            "difference_weekend_minus_weekday_pp": round(difference_pp, 4),
            "difference_computed_from": "unrounded group means",
        },
        "notes": [
            "The reported group statistic is the arithmetic mean of abs(change_pct), in percent (%).",
            "The difference is the weekend mean minus the weekday mean, in percentage points (pp).",
            "Group means and the difference are displayed to 4 decimal places; the difference is computed from unrounded means.",
            "Secondary descriptives describe absolute returns and are not a formal volatility model.",
            "The comparison is descriptive and does not establish a causal weekend effect.",
        ],
    }


def render_markdown(summary: dict[str, Any]) -> str:
    metadata = summary["metadata"]
    validation = summary["validation"]
    results = summary["results"]
    weekend = results["weekend"]
    weekday = results["weekday"]
    difference_pp = results["difference_weekend_minus_weekday_pp"]

    lines: list[str] = [
        "# Weekend vs. weekday absolute Bitcoin returns — autonomous run",
        "",
        f"- **Analysis window:** {metadata['analysis_window_start']} to "
        f"{metadata['analysis_window_end']} inclusive",
        f"- **Date semantics:** {metadata['date_semantics']}",
        f"- **Outcome:** `{metadata['outcome']}` ({metadata['outcome_unit']})",
        f"- **Output folder:** `results/autonomous/`",
        f"- **Generated by:** `{metadata['script']}`",
        f"- **Inputs:** {', '.join(f'`{item}`' for item in metadata['inputs'])}",
        f"- **Raw file SHA-256:** `{metadata['raw_sha256']}`",
        f"- **plan.md SHA-256:** `{metadata['plan_sha256']}`",
        "",
        "## Primary results",
        "",
        "| Group | Definition | n | Mean absolute daily return (%) |",
        "|---|---|---:|---:|",
        f"| Weekend | Saturday–Sunday, UTC | {weekend['n']:,} | "
        f"{weekend['mean_abs_daily_return_pct']:.4f}% |",
        f"| Weekday | Monday–Friday, UTC | {weekday['n']:,} | "
        f"{weekday['mean_abs_daily_return_pct']:.4f}% |",
        f"| Difference | Weekend minus weekday | — | "
        f"**{difference_pp:+.4f} pp** |",
        "",
        "The difference is the weekend mean minus the weekday mean, in percentage "
        "points (pp). It is computed from unrounded means; displayed means are "
        "rounded to 4 decimal places.",
        "",
        "## Secondary descriptives",
        "",
        "| Group | Median (%) | SD (%) | Min (%) | Max (%) | Zero returns |",
        "|---|---:|---:|---:|---:|---:|",
        f"| Weekend | {weekend['median_abs_daily_return_pct']:.4f}% | "
        f"{weekend['sd_abs_daily_return_pct']:.4f}% | "
        f"{weekend['min_abs_daily_return_pct']:.4f}% | "
        f"{weekend['max_abs_daily_return_pct']:.4f}% | "
        f"{weekend['n_zero_change_pct']:,} |",
        f"| Weekday | {weekday['median_abs_daily_return_pct']:.4f}% | "
        f"{weekday['sd_abs_daily_return_pct']:.4f}% | "
        f"{weekday['min_abs_daily_return_pct']:.4f}% | "
        f"{weekday['max_abs_daily_return_pct']:.4f}% | "
        f"{weekday['n_zero_change_pct']:,} |",
        "",
        "SD is the sample standard deviation (ddof=1) of absolute returns. These "
        "secondary descriptives do not change the primary estimand.",
        "",
        "## Sample validation",
        "",
        "| Check | Result |",
        "|---|---|",
        f"| Raw SHA-256 matches plan's abbreviated hash | "
        f"Yes (`{validation['sha256_expected_abbreviated']}`; full: "
        f"`{validation['sha256_actual_full']}`) |",
        f"| Raw data rows | {validation['n_raw_rows']:,} |",
        f"| Filtered rows in window | {validation['n_filtered']:,} |",
        f"| Weekend days in window | {validation['weekend_days']:,} |",
        f"| Weekday days in window | {validation['weekday_days']:,} |",
        f"| Valid outcome rows | {validation['n_valid']:,} |",
        f"| Excluded missing/non-numeric `change_pct` | "
        f"{validation['n_excluded_missing_or_invalid_change_pct']:,} |",
        f"| Duplicate dates | {validation['n_duplicate_dates_full_file']:,} |",
        f"| Missing calendar dates | {validation['n_missing_calendar_dates']:,} |",
        f"| Group counts sum to valid sample | "
        f"{validation['group_counts_sum_to_valid']} |",
        f"| Independent mean recomputation max abs diff | "
        f"{validation['independent_recomputation_max_abs_diff']:.3e} |",
        "",
        "## Row accounting",
        "",
        "| Stage | Rows before | Rows after | Excluded | Reason |",
        "|---|---:|---:|---:|---|",
    ]

    for entry in summary["filter_log"]:
        lines.append(
            f"| {entry['stage']} | {entry['rows_before']:,} | "
            f"{entry['rows_after']:,} | {entry['rows_excluded']:,} | "
            f"{entry['reason']} |"
        )

    lines.extend(["", "## Exclusions", ""])
    excluded_rows = validation["excluded_rows"]
    if excluded_rows:
        lines.append("| Date | Raw `change_pct` | Reason |")
        lines.append("|---|---|---|")
        for row in excluded_rows:
            lines.append(
                f"| {row['date']} | `{row['raw_change_pct']}` | {row['reason']} |"
            )
    else:
        lines.append("No observations were excluded for missing or invalid `change_pct`.")

    lines.extend(["", "## Implementation decisions made autonomously", ""])
    for decision in metadata["implementation_decisions"]:
        lines.append(f"- {decision}")

    lines.extend(
        [
            "",
            "## Interpretation limits",
            "",
            "- The outcome is the mean absolute daily return, a measure of typical "
            "daily magnitude. It is not signed return, standard deviation, or a "
            "formal volatility model.",
            "- The comparison is descriptive. A difference in means does not "
            "establish that the weekend causes different returns.",
            "- No significance test, p-value, confidence interval, or causal claim "
            "is reported in this analysis.",
            "",
            "## Source",
            "",
            f"Maketo, *Bitcoin Historical Prices and Returns by Month and Year*: "
            f"<{metadata['source_credit_url']}>. Dataset README: "
            f"<{metadata['readme_url']}>.",
            "",
        ]
    )
    return "\n".join(lines)


def write_outputs(summary: dict[str, Any]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    (OUT_DIR / "weekend_weekday_abs_returns.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )

    pd.DataFrame(summary["filter_log"]).to_csv(
        OUT_DIR / "weekend_weekday_abs_returns_filter_log.csv", index=False
    )

    weekend = summary["results"]["weekend"]
    weekday = summary["results"]["weekday"]
    difference_pp = summary["results"]["difference_weekend_minus_weekday_pp"]
    stats_df = pd.DataFrame(
        [
            {
                "group": "Weekend",
                "definition": "Saturday-Sunday, UTC",
                **weekend,
                "difference_pp": None,
            },
            {
                "group": "Weekday",
                "definition": "Monday-Friday, UTC",
                **weekday,
                "difference_pp": None,
            },
            {
                "group": "Difference (Weekend - Weekday)",
                "definition": "Weekend mean minus weekday mean",
                "n": None,
                "mean_abs_daily_return_pct": None,
                "median_abs_daily_return_pct": None,
                "sd_abs_daily_return_pct": None,
                "min_abs_daily_return_pct": None,
                "max_abs_daily_return_pct": None,
                "n_zero_change_pct": None,
                "difference_pp": difference_pp,
            },
        ]
    )
    stats_df["n"] = stats_df["n"].astype("Int64")
    stats_df["n_zero_change_pct"] = stats_df["n_zero_change_pct"].astype("Int64")
    stats_df.to_csv(OUT_DIR / "weekend_weekday_abs_returns.csv", index=False)

    (OUT_DIR / "weekend_weekday_abs_returns.md").write_text(
        render_markdown(summary), encoding="utf-8"
    )


def write_failure(error: ValidationError) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "status": "validation_failed",
        "message": error.message,
        "details": error.details,
        "generated_at_utc": utc_timestamp(),
        "script": "src/my_analysis/weekend_weekday_autonomous.py",
        "inputs": ["plan.md", "data/raw/bitcoin_daily_prices.csv"],
    }
    (OUT_DIR / "weekend_weekday_abs_returns_validation_failure.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )

    lines = [
        "# Validation failure: weekend vs. weekday absolute Bitcoin returns",
        "",
        "**Status:** FAILED",
        "",
        f"**Message:** {error.message}",
        "",
        "## Details",
        "",
        "```json",
        json.dumps(error.details, indent=2),
        "```",
        "",
        "No comparison was produced.",
        "",
    ]
    (OUT_DIR / "weekend_weekday_abs_returns_validation_failure.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )


def main() -> None:
    try:
        summary = analyze()
    except ValidationError as error:
        write_failure(error)
        print(f"VALIDATION FAILED: {error.message}")
        for key, value in error.details.items():
            print(f"  {key}: {value}")
        print("No comparison was produced.")
        raise SystemExit(1)

    write_outputs(summary)

    results = summary["results"]
    weekend = results["weekend"]
    weekday = results["weekday"]
    difference_pp = results["difference_weekend_minus_weekday_pp"]

    print("Weekend vs. weekday absolute daily returns (autonomous run)")
    print(
        f"  Weekend: n={weekend['n']:,}, "
        f"mean={weekend['mean_abs_daily_return_pct']:.4f}%"
    )
    print(
        f"  Weekday: n={weekday['n']:,}, "
        f"mean={weekday['mean_abs_daily_return_pct']:.4f}%"
    )
    print(f"  Difference (weekend - weekday): {difference_pp:+.4f} pp")
    print(f"  Outputs written to: {OUT_DIR}")


if __name__ == "__main__":
    main()
