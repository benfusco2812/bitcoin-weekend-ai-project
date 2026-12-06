# Inspection: `data/raw/bitcoin_daily_prices.csv`

- File size: 589,081 bytes
- SHA-256: `e2a3c285a9dcc88f18fada8e4e602ba1b53eaa8eb74ed53e91bf30535cf1f724`
- Line endings: LF
- Header matches expected schema: True

## Row count

- Data rows (excluding header): **5,981**
- Rows read by the `csv` module: 5,981
- Rows by field count: 7 fields: 5981 rows

## Dates

- Earliest date: **2010-07-17**
- Latest date: **2026-11-30**
- Calendar span (inclusive): 5,981 days
- Invalid/unparseable dates: 0
- Duplicate date rows (beyond first occurrence): 0
  - None
- Missing calendar dates inside the range: **0**
- Rows out of chronological order: 0

## Missing values by column

| Column | Missing (empty) |
|---|---:|
| `date` | 0 |
| `open_usd` | 0 |
| `high_usd` | 0 |
| `low_usd` | 0 |
| `close_usd` | 0 |
| `change_pct` | 1 |
| `source_url` | 0 |

- `change_pct` missing: **1**
- First row `change_pct`: '' (expected blank: no prior close)

## Numeric ranges

| Column | N valid | Min | Max | Mean | Median | Zeros | Negatives |
|---|---:|---:|---:|---:|---:|---:|---:|
| `open_usd` | 5,981 | 0.04951 | 124,699 | 22,633.8 | 6,737.78 | 0 | 0 |
| `high_usd` | 5,981 | 0.04951 | 126,236 | 23,094.1 | 6,913.85 | 0 | 0 |
| `low_usd` | 5,981 | 0.01 | 123,102 | 22,135.8 | 6,565.01 | 0 | 0 |
| `close_usd` | 5,981 | 0.04951 | 124,697 | 22,643.7 | 6,740.55 | 0 | 0 |
| `change_pct` | 5,980 | -49.45 | 73.38 | 0.347592 | 0.12 | 40 | 2,819 |

## Consistency checks

| Check | Rows violating |
|---|---:|
| `high_lt_low` | 0 |
| `high_lt_open` | 0 |
| `high_lt_close` | 0 |
| `low_gt_open` | 0 |
| `low_gt_close` | 0 |
| `non_positive_price` | 0 |

### Price outliers (flagged, not removed)

- Rows with high/low ratio > 2: 11
- Largest high/low ratio: 2010-10-08 — open 0.067, high 0.088, low 0.01, close 0.08685, change_pct 29.63, high/low 8.8
- Lowest low: 2010-10-08 — open 0.067, high 0.088, low 0.01, close 0.08685, change_pct 29.63, high/low 8.8

`change_pct` vs. candidate definitions (percentage points):

| Candidate definition | N compared | Max abs diff | N diff > 0.011 | N diff > 0.02 |
|---|---:|---:|---:|---:|
| `close_to_close` | 5,980 | 0.005 | 0 | 0 |
| `open_to_close` | 5,980 | 44.6268 | 702 | 392 |
| `close_to_next_open` | 5,979 | 73.38 | 5,924 | 5,905 |

## Source URLs

- Blank: 0
- Unique non-blank: 17
- Hosts: maketo.com

## Column descriptions and units

| Column | Description | Units / format | Verified? |
|---|---|---|---|
| `date` | Calendar date of the observation | `YYYY-MM-DD` | Parsed successfully for all rows; timezone/exchange day boundary **not verifiable** from the file. |
| `open_usd` | Daily opening price | USD per 1 BTC | Numeric and positive; exact exchange/aggregation method **not verifiable** from the file. |
| `high_usd` | Daily high price | USD per 1 BTC | Numeric and positive; source/aggregation **not verifiable**. |
| `low_usd` | Daily low price | USD per 1 BTC | Numeric and positive; source/aggregation **not verifiable**. |
| `close_usd` | Daily closing price | USD per 1 BTC | Numeric and positive; close time/timezone **not verifiable**. |
| `change_pct` | Percent change, apparently close-to-close | Percentage points (e.g. `73.38` = +73.38%) | Definition checked empirically (see table above); exact rounding rule and source **not fully verifiable**. |
| `source_url` | URL of the source page for the observation | URL string | Host and URL format verified; page content/version **not verified** here. |
