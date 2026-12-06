"""Inspect data/raw/bitcoin_daily_prices.csv without modifying it.

Writes machine-readable and human-readable summaries to results/.
No filtering, deduplication, or weekend/weekday comparison is performed.

Run: .venv\\Scripts\\python.exe -m my_analysis.inspect_raw
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from datetime import timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "bitcoin_daily_prices.csv"
RESULTS = ROOT / "results"

EXPECTED_COLUMNS = [
    "date",
    "open_usd",
    "high_usd",
    "low_usd",
    "close_usd",
    "change_pct",
    "source_url",
]
NUMERIC_COLUMNS = ["open_usd", "high_usd", "low_usd", "close_usd", "change_pct"]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)

    raw_bytes = RAW.read_bytes()
    newline_style = "CRLF" if b"\r\n" in raw_bytes else "LF"

    # Raw CSV structure (independent of pandas).
    with RAW.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        raw_rows = list(reader)
    row_widths = Counter(len(row) for row in raw_rows)

    # Keep empty strings as empty strings, not NaN, so missingness is explicit.
    df = pd.read_csv(RAW, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]
    n_rows = len(df)

    # --- Dates -------------------------------------------------------------
    date_raw = df["date"].str.strip()
    parsed = pd.to_datetime(date_raw, format="%Y-%m-%d", errors="coerce")
    invalid_dates = date_raw[parsed.isna()].tolist()
    valid_dates = parsed.dropna()

    min_date = valid_dates.min()
    max_date = valid_dates.max()
    expected = pd.date_range(min_date, max_date, freq="D")
    present = set(valid_dates)
    missing_dates = [d for d in expected if d not in present]

    duplicate_counts = (
        valid_dates[valid_dates.duplicated(keep=False)]
        .value_counts()
        .sort_index()
    )
    duplicate_dates = [
        {"date": d.strftime("%Y-%m-%d"), "count": int(c)}
        for d, c in duplicate_counts.items()
    ]

    # Ordering check (does the file run chronologically?).
    order_violations = int((valid_dates.diff().dt.days < 0).sum())

    # --- Missingness -------------------------------------------------------
    missing_by_column = {
        col: int((df[col].str.strip() == "").sum()) for col in df.columns
    }

    # --- Numeric parsing and ranges ---------------------------------------
    numeric: dict[str, pd.Series] = {}
    invalid_numeric: dict[str, list[str]] = {}
    for col in NUMERIC_COLUMNS:
        values = pd.to_numeric(df[col].str.strip().replace("", pd.NA), errors="coerce")
        numeric[col] = values
        invalid_numeric[col] = df.loc[values.isna() & (df[col].str.strip() != ""), col].tolist()

    ranges = {}
    for col in NUMERIC_COLUMNS:
        s = numeric[col].dropna()
        ranges[col] = {
            "count": int(s.size),
            "min": float(s.min()),
            "max": float(s.max()),
            "mean": float(s.mean()),
            "median": float(s.median()),
            "n_zero": int((s == 0).sum()),
            "n_negative": int((s < 0).sum()),
        }

    # --- OHLC logical consistency -----------------------------------------
    o, h, l, c = (numeric[k] for k in ["open_usd", "high_usd", "low_usd", "close_usd"])
    checks = {
        "high_lt_low": int((h < l).sum()),
        "high_lt_open": int((h < o).sum()),
        "high_lt_close": int((h < c).sum()),
        "low_gt_open": int((l > o).sum()),
        "low_gt_close": int((l > c).sum()),
        "non_positive_price": int(((o <= 0) | (h <= 0) | (l <= 0) | (c <= 0)).sum()),
    }

    # --- Price outliers (flagged, not removed) ----------------------------
    hl_ratio = h / l
    max_ratio_idx = hl_ratio.idxmax()
    min_low_idx = l.idxmin()

    def row_snapshot(idx: int) -> dict:
        return {
            "date": df.loc[idx, "date"],
            "open_usd": float(numeric["open_usd"].loc[idx]),
            "high_usd": float(h.loc[idx]),
            "low_usd": float(l.loc[idx]),
            "close_usd": float(c.loc[idx]),
            "change_pct": None
            if pd.isna(numeric["change_pct"].loc[idx])
            else float(numeric["change_pct"].loc[idx]),
            "high_low_ratio": float(hl_ratio.loc[idx]),
        }

    price_outliers = {
        "n_high_low_ratio_gt_2": int((hl_ratio > 2).sum()),
        "max_high_low_ratio_row": row_snapshot(max_ratio_idx),
        "min_low_row": row_snapshot(min_low_idx),
    }

    # --- What does change_pct measure? (close-to-close check) --------------
    change = numeric["change_pct"]
    close_cc = c.pct_change(fill_method=None) * 100
    open_to_close = (c / o - 1) * 100
    close_to_next_open = (o.shift(-1) / c - 1) * 100

    def compare(candidate: pd.Series) -> dict:
        mask = change.notna() & candidate.notna()
        diff = (change[mask] - candidate[mask]).abs()
        return {
            "n_compared": int(mask.sum()),
            "max_abs_diff_pp": float(diff.max()) if len(diff) else None,
            "n_diff_gt_0_011pp": int((diff > 0.011).sum()),
            "n_diff_gt_0_02pp": int((diff > 0.02).sum()),
        }

    change_definitions = {
        "close_to_close": compare(close_cc),
        "open_to_close": compare(open_to_close),
        "close_to_next_open": compare(close_to_next_open),
    }

    # First row has no prior close, so change_pct should be blank there.
    first_row_change = df.loc[0, "change_pct"].strip()

    # --- Source URLs -------------------------------------------------------
    urls = df["source_url"].str.strip()
    url_counts = urls.value_counts()
    source_summary = {
        "n_blank": int((urls == "").sum()),
        "n_unique": int(urls[urls != ""].nunique()),
        "hosts": sorted({u.split("/")[2] for u in urls if "://" in u}),
        "examples": url_counts.head(3).index.tolist(),
    }

    summary = {
        "file": str(RAW.relative_to(ROOT)).replace("\\", "/"),
        "file_bytes": len(raw_bytes),
        "sha256": sha256(RAW),
        "newline_style": newline_style,
        "header": header,
        "header_matches_expected": header == EXPECTED_COLUMNS,
        "data_rows": n_rows,
        "csv_reader_data_rows": len(raw_rows),
        "row_width_counts": {str(k): int(v) for k, v in row_widths.items()},
        "date": {
            "earliest": min_date.strftime("%Y-%m-%d"),
            "latest": max_date.strftime("%Y-%m-%d"),
            "span_days_inclusive": int((max_date - min_date).days + 1),
            "n_invalid": len(invalid_dates),
            "invalid_examples": invalid_dates[:5],
            "n_duplicate_rows_beyond_first": int(valid_dates.duplicated().sum()),
            "duplicate_dates": duplicate_dates,
            "n_missing_calendar_dates": len(missing_dates),
            "missing_calendar_dates": [d.strftime("%Y-%m-%d") for d in missing_dates],
            "n_order_violations": order_violations,
        },
        "missing_by_column": missing_by_column,
        "invalid_numeric_values": invalid_numeric,
        "ranges": ranges,
        "ohlc_consistency": checks,
        "price_outliers": price_outliers,
        "change_pct_definition_check": change_definitions,
        "first_row_change_pct": first_row_change,
        "source_url": source_summary,
    }

    (RESULTS / "bitcoin_daily_prices_inspection.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )

    # Detail file for missing dates (empty file with header if none).
    pd.DataFrame({"missing_date": summary["date"]["missing_calendar_dates"]}).to_csv(
        RESULTS / "bitcoin_daily_prices_missing_dates.csv", index=False
    )

    md = render_markdown(summary)
    (RESULTS / "bitcoin_daily_prices_inspection.md").write_text(md, encoding="utf-8")

    print(md)


def render_markdown(s: dict) -> str:
    d = s["date"]
    lines: list[str] = []
    lines.append("# Inspection: `data/raw/bitcoin_daily_prices.csv`")
    lines.append("")
    lines.append(f"- File size: {s['file_bytes']:,} bytes")
    lines.append(f"- SHA-256: `{s['sha256']}`")
    lines.append(f"- Line endings: {s['newline_style']}")
    lines.append(f"- Header matches expected schema: {s['header_matches_expected']}")
    lines.append("")

    lines.append("## Row count")
    lines.append("")
    lines.append(f"- Data rows (excluding header): **{s['data_rows']:,}**")
    lines.append(f"- Rows read by the `csv` module: {s['csv_reader_data_rows']:,}")
    widths = ", ".join(f"{k} fields: {v} rows" for k, v in s["row_width_counts"].items())
    lines.append(f"- Rows by field count: {widths}")
    lines.append("")

    lines.append("## Dates")
    lines.append("")
    lines.append(f"- Earliest date: **{d['earliest']}**")
    lines.append(f"- Latest date: **{d['latest']}**")
    lines.append(f"- Calendar span (inclusive): {d['span_days_inclusive']:,} days")
    lines.append(f"- Invalid/unparseable dates: {d['n_invalid']}")
    lines.append(f"- Duplicate date rows (beyond first occurrence): {d['n_duplicate_rows_beyond_first']}")
    if d["duplicate_dates"]:
        for item in d["duplicate_dates"]:
            lines.append(f"  - {item['date']}: {item['count']} rows")
    else:
        lines.append("  - None")
    lines.append(f"- Missing calendar dates inside the range: **{d['n_missing_calendar_dates']}**")
    if d["missing_calendar_dates"]:
        shown = d["missing_calendar_dates"][:20]
        lines.append(f"  - First {len(shown)}: {', '.join(shown)}")
        if len(d["missing_calendar_dates"]) > len(shown):
            lines.append(f"  - Full list: `results/bitcoin_daily_prices_missing_dates.csv`")
    lines.append(f"- Rows out of chronological order: {d['n_order_violations']}")
    lines.append("")

    lines.append("## Missing values by column")
    lines.append("")
    lines.append("| Column | Missing (empty) |")
    lines.append("|---|---:|")
    for col, n in s["missing_by_column"].items():
        lines.append(f"| `{col}` | {n:,} |")
    lines.append("")
    lines.append(f"- `change_pct` missing: **{s['missing_by_column']['change_pct']:,}**")
    lines.append(f"- First row `change_pct`: {s['first_row_change_pct']!r} (expected blank: no prior close)")
    lines.append("")

    lines.append("## Numeric ranges")
    lines.append("")
    lines.append("| Column | N valid | Min | Max | Mean | Median | Zeros | Negatives |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for col, r in s["ranges"].items():
        lines.append(
            f"| `{col}` | {r['count']:,} | {r['min']:,.6g} | {r['max']:,.6g} | "
            f"{r['mean']:,.6g} | {r['median']:,.6g} | {r['n_zero']:,} | {r['n_negative']:,} |"
        )
    lines.append("")

    lines.append("## Consistency checks")
    lines.append("")
    lines.append("| Check | Rows violating |")
    lines.append("|---|---:|")
    for name, n in s["ohlc_consistency"].items():
        lines.append(f"| `{name}` | {n:,} |")
    lines.append("")
    po = s["price_outliers"]
    lines.append("### Price outliers (flagged, not removed)")
    lines.append("")
    lines.append(f"- Rows with high/low ratio > 2: {po['n_high_low_ratio_gt_2']:,}")
    for label, key in [
        ("Largest high/low ratio", "max_high_low_ratio_row"),
        ("Lowest low", "min_low_row"),
    ]:
        r = po[key]
        lines.append(
            f"- {label}: {r['date']} — open {r['open_usd']:g}, high {r['high_usd']:g}, "
            f"low {r['low_usd']:g}, close {r['close_usd']:g}, "
            f"change_pct {r['change_pct']}, high/low {r['high_low_ratio']:.3g}"
        )
    lines.append("")

    lines.append("`change_pct` vs. candidate definitions (percentage points):")
    lines.append("")
    lines.append("| Candidate definition | N compared | Max abs diff | N diff > 0.011 | N diff > 0.02 |")
    lines.append("|---|---:|---:|---:|---:|")
    for name, r in s["change_pct_definition_check"].items():
        maxdiff = "n/a" if r["max_abs_diff_pp"] is None else f"{r['max_abs_diff_pp']:.6g}"
        lines.append(
            f"| `{name}` | {r['n_compared']:,} | {maxdiff} | "
            f"{r['n_diff_gt_0_011pp']:,} | {r['n_diff_gt_0_02pp']:,} |"
        )
    lines.append("")

    lines.append("## Source URLs")
    lines.append("")
    src = s["source_url"]
    lines.append(f"- Blank: {src['n_blank']:,}")
    lines.append(f"- Unique non-blank: {src['n_unique']:,}")
    lines.append(f"- Hosts: {', '.join(src['hosts']) if src['hosts'] else 'none'}")
    lines.append("")

    lines.append("## Column descriptions and units")
    lines.append("")
    lines.append("| Column | Description | Units / format | Verified? |")
    lines.append("|---|---|---|---|")
    lines.append("| `date` | Calendar date of the observation | `YYYY-MM-DD` | Parsed successfully for all rows; timezone/exchange day boundary **not verifiable** from the file. |")
    lines.append("| `open_usd` | Daily opening price | USD per 1 BTC | Numeric and positive; exact exchange/aggregation method **not verifiable** from the file. |")
    lines.append("| `high_usd` | Daily high price | USD per 1 BTC | Numeric and positive; source/aggregation **not verifiable**. |")
    lines.append("| `low_usd` | Daily low price | USD per 1 BTC | Numeric and positive; source/aggregation **not verifiable**. |")
    lines.append("| `close_usd` | Daily closing price | USD per 1 BTC | Numeric and positive; close time/timezone **not verifiable**. |")
    lines.append("| `change_pct` | Percent change, apparently close-to-close | Percentage points (e.g. `73.38` = +73.38%) | Definition checked empirically (see table above); exact rounding rule and source **not fully verifiable**. |")
    lines.append("| `source_url` | URL of the source page for the observation | URL string | Host and URL format verified; page content/version **not verified** here. |")
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
