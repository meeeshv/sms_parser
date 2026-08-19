# BigQuery Bank Balance Pipeline — Execution Guide

Extract bank account balances from SMS data in `bachatt-bigquery-project.user_sms.user_sms_messages` and write results to a new BigQuery table. The entire pipeline runs inside BigQuery — no data is downloaded, no ML runtime needed.

---

## How It Works

The `run_bq_pipeline.py` script submits a single SQL job to BigQuery that:
1. Parses the sender ID from `meta_info` JSON
2. Filters to DLT-format bank senders only (e.g. `AD-HDFCBK-XX`)
3. Computes keyword feature flags on each SMS (transaction, balance, demat, OTP, etc.)
4. Applies rule-based labeling to classify real bank messages vs. noise
5. Extracts masked account number and balance via regex
6. Aggregates to one row per user × bank account

**Why SQL instead of Python?** The table has ~8B rows. Downloading to Python would take hours and cost ~$22. Running entirely in BigQuery costs ~$9 and finishes in 30–60 min.

---

## Cost Estimate

The table is partitioned on `received_at`. The pipeline filters by date in the very first query step, so BigQuery skips all partitions outside the window — you only pay for the months you actually scan.

| Step | Cost | Time |
|---|---|---|
| Install & auth | $0 | 2 min |
| Create bank lookup table (150 rows) | ~$0 | 1 min |
| Dry run (estimate cost) | $0 | 30 sec |
| **Full run — last 12 months** (default) | **~$0.75** | **5–15 min** |
| Full run — last 18 months | ~$1.10 | 10–20 min |
| Full run — all history (~8B rows) | ~$9 | 30–60 min |
| Incremental runs (daily after that) | ~$0.01–0.05 | 1–3 min |

Cost driver: 4 of 11 columns scanned × months in window × $5/TB.

---

## Step-by-Step Instructions

### Step 1 — Install dependencies

```bash
cd sms_parsing
pip install google-cloud-bigquery db-dtypes
```

### Step 2 — Authenticate with GCP

```bash
gcloud auth application-default login
```

If `gcloud` is not installed: [Install Google Cloud SDK](https://cloud.google.com/sdk/docs/install)

### Step 3 — Dry run (check cost before spending money)

```bash
python run_bq_pipeline.py --dry-run
```

Expected output (default 12-month window, with partition pruning):
```
[DRY RUN] Bytes to be scanned : 152.4 GB (0.15 TB)
[DRY RUN] Estimated cost       : $0.76
[DRY RUN] No data written.
```

To adjust the lookback window:
```bash
python run_bq_pipeline.py --dry-run --lookback-months 6   # cheaper, last 6 months only
python run_bq_pipeline.py --dry-run --lookback-months 18  # more history
```

### Step 4 — Run the full pipeline

```bash
# Default: last 12 months (~$0.75)
python run_bq_pipeline.py

# Or specify a custom window
python run_bq_pipeline.py --lookback-months 18
```

This creates/replaces `bachatt-bigquery-project.user_sms.user_bank_balances`. Expected output:

```
Creating lookup table: bachatt-bigquery-project.user_sms.bank_sender_mapping (150 entries)...
  Done. 150 sender codes loaded.

Running FULL pipeline...
  Source        : bachatt-bigquery-project.user_sms.user_sms_messages
  Output        : bachatt-bigquery-project.user_sms.user_bank_balances
  Lookup        : bachatt-bigquery-project.user_sms.bank_sender_mapping
  Lookback      : 12 months (partition pruning active)

Job submitted: bqjob_xxxx
Waiting for job to complete...

Done in 8.4 min
  Bytes processed : 152.4 GB
  Actual cost     : $0.76
  Rows written    : 3,241,087

Output table: bachatt-bigquery-project.user_sms.user_bank_balances
```

### Step 4b — Incremental runs (after first full run)

Only processes SMS messages newer than the last run. Run this daily or on-demand.

```bash
python run_bq_pipeline.py --incremental
```

---

## Output Table: `user_sms.user_bank_balances`

One row per user × bank account.

| Column | Type | Description |
|---|---|---|
| `user_id` | STRING | |
| `account_number` | STRING | e.g. `XXXX6193` (last 4 digits only) |
| `bank_name` | STRING | e.g. `HDFC Bank` |
| `latest_balance` | FLOAT64 | Most recent balance seen in SMS |
| `avg_balance_1m` | FLOAT64 | Average balance over last 30 days |
| `avg_balance_3m` | FLOAT64 | Average balance over last 90 days |
| `recency_days` | INT64 | Days since last transaction SMS |
| `vintage_days` | INT64 | Days between first and last SMS for this account |
| `total_transactions` | INT64 | Number of bank SMS messages for this account |
| `processed_through` | TIMESTAMP | Latest `received_at` processed (used for incremental mode) |
| `processed_at` | TIMESTAMP | When this pipeline ran |

Partitioned on `DATE(processed_at)`, clustered on `user_id`.

---

## Verification Queries

Run these in BigQuery console after the pipeline completes.

```sql
-- 1. Row count and user coverage
SELECT
  COUNT(*) AS total_accounts,
  COUNT(DISTINCT user_id) AS users_with_accounts
FROM `bachatt-bigquery-project.user_sms.user_bank_balances`;

-- 2. Spot-check a specific user
SELECT *
FROM `bachatt-bigquery-project.user_sms.user_bank_balances`
WHERE user_id = '<paste_user_id_here>'
ORDER BY latest_balance DESC;

-- 3. Cross-check: verify latest_balance against raw SMS
SELECT body_text, received_at
FROM `bachatt-bigquery-project.user_sms.user_sms_messages`
WHERE user_id = '<paste_user_id_here>'
  AND REGEXP_CONTAINS(LOWER(body_text), r'balance|bal')
ORDER BY received_at DESC
LIMIT 10;
```

---

## Troubleshooting

**`bank_name` is NULL for most rows**
The `meta_info` JSON column may be double-encoded. In `run_bq_pipeline.py`, find the `parsed` CTE and change:
```python
JSON_VALUE(meta_info, '$.sender')
```
to:
```python
JSON_VALUE(PARSE_JSON(meta_info), '$.sender')
```

**Dry run shows unexpectedly high bytes (much more than ~150 GB for 12 months)**
The partition pruning may not be kicking in. Verify the table is partitioned on `received_at` in BQ console → table schema → Details tab.

**`google.auth.exceptions.DefaultCredentialsError`**
Run `gcloud auth application-default login` and try again.

**Job fails with "Access Denied"**
Ensure your GCP account has `BigQuery Data Editor` and `BigQuery Job User` roles on `bachatt-bigquery-project`.

**`latest_balance` is NULL for many accounts**
Normal — many bank SMS messages don't include the current balance (e.g. UPI payment confirmations). Only messages with explicit balance text contribute to this field.
