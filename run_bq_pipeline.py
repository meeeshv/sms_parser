"""
BigQuery SMS Financial Pipeline
================================
Runs the full SMS parsing pipeline entirely inside BigQuery.
No data is downloaded locally — all processing happens in BQ's distributed engine.

Input:  bachatt-bigquery-project.user_sms.user_sms_messages
Output: bachatt-bigquery-project.user_sms.user_financial_profiles  (one row per user)

Usage:
    python run_bq_pipeline.py              # Full run
    python run_bq_pipeline.py --dry-run    # Estimate cost without running
    python run_bq_pipeline.py --setup-only # Only create the bank sender lookup table
"""

import argparse
import time
from google.cloud import bigquery

PROJECT = "bachatt-bigquery-project"
DATASET = "user_sms"
SOURCE_TABLE = f"{PROJECT}.{DATASET}.user_sms_messages"
OUTPUT_TABLE = f"{PROJECT}.{DATASET}.user_bank_balances"
PROFILE_TABLE = f"{PROJECT}.{DATASET}.user_financial_profiles"
MAPPING_TABLE = f"{PROJECT}.{DATASET}.bank_sender_mapping"

BANK_MAPPING = {
    # === Public Sector Banks (PSBs) ===
    "SBIBNK": "State Bank of India", "CBSSBI": "State Bank of India",
    "SBIUPI": "State Bank of India", "SBIINB": "State Bank of India",
    "SBYONO": "State Bank of India", "SBIPSG": "State Bank of India",
    "SBICGV": "State Bank of India", "SBICRD": "SBI Card",
    "PNBSMS": "Punjab National Bank", "PNBALR": "Punjab National Bank",
    "BOBTXN": "Bank of Baroda", "BOBSMS": "Bank of Baroda", "BOBOTP": "Bank of Baroda",
    "CANBNK": "Canara Bank", "CNRBNK": "Canara Bank", "CANARA": "Canara Bank",
    "UNIONB": "Union Bank of India", "UBIBNK": "Union Bank of India",
    "CBIBNK": "Central Bank of India", "CNTBNK": "Central Bank of India",
    "CENBOI": "Central Bank of India", "CENTBK": "Central Bank of India",
    "IOBSMS": "Indian Overseas Bank", "IOBBKS": "Indian Overseas Bank",
    "IOBCHN": "Indian Overseas Bank",
    "BOMBNK": "Bank of Maharashtra", "MAHBNK": "Bank of Maharashtra", "MAHABK": "Bank of Maharashtra",
    "UCOBNK": "UCO Bank", "UCOSMS": "UCO Bank",
    "PSBBNK": "Punjab and Sind Bank", "PSBANX": "Punjab and Sind Bank", "PSBANK": "Punjab and Sind Bank",
    "BOIIND": "Bank of India", "BOICMP": "Bank of India", "BOINJG": "Bank of India",
    "INDBNK": "Indian Bank", "INDNBK": "Indian Bank",

    # === Private Sector Banks ===
    "HDFCBK": "HDFC Bank", "HDFCBN": "HDFC Bank", "HDFCMB": "HDFC Bank",
    "ICICIT": "ICICI Bank", "ICICIO": "ICICI Bank", "ICICIB": "ICICI Bank", "ICIOTP": "ICICI Bank",
    "AXISBK": "Axis Bank", "AXISBN": "Axis Bank",
    "KOTAKB": "Kotak Mahindra Bank", "KOTAKA": "Kotak Mahindra Bank",
    "INDUSB": "IndusInd Bank", "INDUSO": "IndusInd Bank",
    "YESBNK": "Yes Bank",
    "IDFCFB": "IDFC First Bank",
    "IDBIBN": "IDBI Bank", "IDBIBK": "IDBI Bank",
    "FEDBNK": "Federal Bank",
    "RBLBNK": "RBL Bank", "RBLCRD": "RBL Bank", "RBLOXC": "RBL Bank",
    "JKBANK": "Jammu & Kashmir Bank", "JKBSMS": "Jammu & Kashmir Bank",
    "KARBNK": "Karnataka Bank", "KARBKS": "Karnataka Bank",
    "KVYBNK": "Karur Vysya Bank", "KVBANK": "Karur Vysya Bank",
    "NAINBK": "Nainital Bank",
    "SBMIND": "SBM Bank India",
    "DCBSPN": "DCB Bank",
    "TMBANK": "Tamilnad Mercantile Bank",
    "BDNSMS": "Bandhan Bank",
    "SVCBNK": "SVC Co-operative Bank",
    "ATMSBI": "State Bank of India",

    # === Small Finance Banks ===
    "AUBANK": "AU Small Finance Bank", "AUCBAC": "AU Small Finance Bank",
    "EQUITA": "Equitas Small Finance Bank", "EQTSFB": "Equitas Small Finance Bank",
    "EQUTAS": "Equitas Small Finance Bank",
    "UJJIVN": "Ujjivan Small Finance Bank", "UJVSFB": "Ujjivan Small Finance Bank",
    "ESAFBK": "ESAF Small Finance Bank", "ESAFBN": "ESAF Small Finance Bank",
    "JANABN": "Jana Small Finance Bank", "JANSFB": "Jana Small Finance Bank",
    "UTKBNK": "Utkarsh Small Finance Bank", "UTKSFB": "Utkarsh Small Finance Bank",
    "SRYODY": "Suryoday Small Finance Bank", "SURSFB": "Suryoday Small Finance Bank",
    "SHIVAL": "Shivalik Small Finance Bank", "SHVSFB": "Shivalik Small Finance Bank",
    "CAPSFB": "Capital Small Finance Bank", "CAPBKS": "Capital Small Finance Bank",
    "SLICEB": "Slice Small Finance Bank", "SLCSFB": "Slice Small Finance Bank", "SLCEIT": "Slice",
    "NRTEAS": "North East Small Finance Bank", "NESFB": "North East Small Finance Bank",
    "SSFBNK": "Suryoday Small Finance Bank",
    "UNTYBK": "Unity Small Finance Bank", "UNTYBA": "Unity Small Finance Bank",

    # === Payment Banks ===
    "AIRBNK": "Airtel Payments Bank",
    "PAYTMB": "Paytm Payments Bank", "PYTMBK": "Paytm Payments Bank",
    "JIOPBN": "Jio Payments Bank", "JIOPBK": "Jio Payments Bank", "JIOPBS": "Jio Payments Bank",
    "DOPBNK": "India Post Payments Bank",
    "NSDLPB": "NSDL Payments Bank",
    "FINOBK": "Fino Payments Bank",
    "iPaytm": "Paytm Payments Bank", "IPAYTM": "Paytm Payments Bank",
    "IPBMSG": "India Post Payments Bank",

    # === Regional Rural Banks & Co-operative Banks ===
    "APRGBN": "Andhra Pradesh Grameena Vikas Bank", "APGVBK": "Andhra Pradesh Grameena Vikas Bank",
    "ARYPRB": "Arunachal Pradesh Rural Bank", "APRURB": "Arunachal Pradesh Rural Bank",
    "ASMGRB": "Assam Gramin Vikash Bank", "AGVBKS": "Assam Gramin Vikash Bank",
    "BIHGRB": "Bihar Gramin Bank", "BGRBKS": "Bihar Gramin Bank",
    "CHHGRB": "Chhattisgarh Gramin Bank", "CGRBKS": "Chhattisgarh Gramin Bank",
    "GUJGRB": "Gujarat Gramin Bank", "GGRBKS": "Gujarat Gramin Bank",
    "HARGRB": "Haryana Gramin Bank", "HGRBKS": "Haryana Gramin Bank",
    "HIMGRB": "Himachal Pradesh Gramin Bank", "HPGRBK": "Himachal Pradesh Gramin Bank",
    "JKGRMB": "Jammu and Kashmir Grameen Bank", "JKGRBK": "Jammu and Kashmir Grameen Bank",
    "JHKGRB": "Jharkhand Gramin Bank", "JGRBKS": "Jharkhand Gramin Bank",
    "KBSLAB": "Krishna Bhima Samruddhi Local Area Bank",
    "CCLLAB": "Coastal Local Area Bank",
    "TNGBNK": "Tamil Nadu Grama Bank",
    "BUPGBX": "Baroda UP Gramin Bank", "BUPGBK": "Baroda UP Gramin Bank",
    "SHGSMS": "SH Gramin Sahakari Bank",
    "PGBSMS": "Punjab Gramin Bank",
    "RGBNKS": "Regional Rural Bank",
    "RMGBBK": "Regional Rural Bank",
    "BGGBXX": "Baroda Gujarat Gramin Bank",
    "CGBBBK": "Chikhali Gramin Bank",
    "CRGBAD": "Cooperative Rural Gramin Bank",
    "KJSBTR": "Kallappanna Awade Ichalkaranji Janata Sahakari Bank",
    "JSBRYP": "Janata Sahakari Bank",
    "SSBMAN": "Sharad Sahakari Bank Manchar",
    "SAYOGB": "Sahayog Cooperative Bank",
    "PANIPT": "Panipat Urban Cooperative Bank",
    "PDCBNK": "PDC Bank", "PDCBBK": "PDC Bank",
    "TIDEPF": "Tide (Transcorp Prepaid)",
}


def setup_bank_mapping(client: bigquery.Client) -> None:
    """Create/replace the bank_sender_mapping lookup table from BANK_MAPPING dict."""
    print(f"Creating lookup table: {MAPPING_TABLE} ({len(BANK_MAPPING)} entries)...")

    rows = [{"sender_code": k, "bank_name": v} for k, v in BANK_MAPPING.items()]
    schema = [
        bigquery.SchemaField("sender_code", "STRING"),
        bigquery.SchemaField("bank_name", "STRING"),
    ]

    table_ref = bigquery.Table(MAPPING_TABLE, schema=schema)
    table_ref.description = "Bank DLT sender code to bank name mapping for SMS parsing pipeline"

    client.delete_table(MAPPING_TABLE, not_found_ok=True)
    client.create_table(table_ref)
    errors = client.insert_rows_json(MAPPING_TABLE, rows)

    if errors:
        raise RuntimeError(f"Failed to insert rows: {errors}")

    print(f"  Done. {len(rows)} sender codes loaded.")


def build_sql(lookback_months: int = 12) -> str:
    """Build the main pipeline SQL."""

    date_filter = f"\n      AND received_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {lookback_months} MONTH)"
    create_clause = f"""CREATE OR REPLACE TABLE `{OUTPUT_TABLE}`
PARTITION BY DATE(processed_at)
OPTIONS (
  clustering_fields = ["user_id"],
  description = "Bank account balances extracted from SMS messages. Generated by run_bq_pipeline.py."
)
AS"""

    return f"""
{create_clause}

WITH

-- Step 1: Extract all fields from meta_info only (cost optimization).
-- Only meta_info + received_at columns are scanned. received_at is kept
-- as a column reference for partition pruning.
-- Deduplicates by (user_id, sms_id) — sms_id is device-local, so
-- different users share the same sms_ids. Must include user_id.
parsed AS (
  SELECT
    JSON_VALUE(meta_info, '$.user_id') AS user_id,
    JSON_VALUE(meta_info, '$.message_body') AS body_text,
    received_at,
    COALESCE(
      JSON_VALUE(meta_info, '$.sender'),
      REGEXP_EXTRACT(meta_info, r'"sender"\\s*:\\s*"([^"]+)"')
    ) AS sender
  FROM `{SOURCE_TABLE}`
  WHERE
    meta_info IS NOT NULL
    AND received_at IS NOT NULL{date_filter}
    AND JSON_VALUE(meta_info, '$.message_body') IS NOT NULL
  QUALIFY ROW_NUMBER() OVER (PARTITION BY JSON_VALUE(meta_info, '$.user_id'), JSON_VALUE(meta_info, '$.sms_id') ORDER BY received_at) = 1
),

-- Step 2: Keep only DLT-format senders (format: XX-SENDERCODE-YY).
-- Drops phone numbers and malformed senders.
dlt_filtered AS (
  SELECT
    user_id,
    body_text,
    received_at,
    sender,
    SPLIT(sender, '-')[SAFE_OFFSET(1)] AS clean_sender
  FROM parsed
  WHERE
    sender IS NOT NULL
    AND REGEXP_CONTAINS(sender, r'^[A-Za-z0-9]+-[A-Za-z0-9]+-[A-Za-z0-9]+$')
    AND NOT REGEXP_CONTAINS(sender, r'^\\d+$')
),

-- Step 3: Join with bank sender lookup to get bank name and known-bank flag.
with_bank AS (
  SELECT
    d.user_id,
    d.body_text,
    d.received_at,
    d.sender,
    d.clean_sender,
    m.bank_name,
    (m.bank_name IS NOT NULL) AS sender_in_bank_mapping,
    LOWER(d.sender) LIKE '%cdsl%' AS is_cdsl_sender,
    LOWER(d.sender) LIKE '%nsdl%' AS is_nsdl_sender
  FROM dlt_filtered d
  LEFT JOIN `{MAPPING_TABLE}` m ON d.clean_sender = m.sender_code
),

-- Step 4: Compute all keyword feature flags inline.
-- These mirror the BankAccountFeatureExtractor in feature_engineering.py.
with_features AS (
  SELECT
    *,
    LOWER(body_text) AS body_lower,
    REGEXP_CONTAINS(LOWER(body_text),
      r'debited|credited|withdrawn|deposited|transferred|debit|credit|withdrawal|deposit|transfer|\\bpaid\\b|\\breceived\\b|\\bsent\\b|\\btransaction\\b|\\btxn\\b|\\bdr\\b|\\bcr\\b|\\bdr\\.\\b|\\bcr\\.\\b|payment|spent|purchase|refund|reversed'
    ) AS has_transaction_keyword,
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\bbal\\b|balance|avl\\s+bal|available\\s+bal|curr\\s+bal|current\\s+balance|a/c\\s+bal|ac\\s+bal|eff\\s+bal|effective\\s+balance'
    ) AS has_balance_keyword,
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\brs\\.?\\s*\\d|\\binr\\s*\\d|\\bamount\\b|\\bamt\\b'
    ) AS has_amount,
    REGEXP_CONTAINS(LOWER(body_text),
      r'demat|\\bcdsl\\b|\\bnsdl\\b|holdings|\\bshares\\b|\\bequity\\b|portfolio|mutual\\s+fund|securities|\\bbse\\b|\\bnse\\b|\\bipo\\b|\\bnav\\b|\\bfolio\\b'
    ) AS has_demat_keyword,
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\boffer\\b|click\\s+here|apply\\s+now|cashback|\\brewards\\b|\\bdiscount\\b|\\bsale\\b|upgrade|exclusive|pre-approved|\\beligible\\b'
    ) AS has_promotional_keyword,
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\botp\\b|one\\s+time\\s+password|verification\\s+code|\\bkyc\\b|\\bmpin\\b|\\blogin\\b'
    ) AS has_service_keyword,
    REGEXP_CONTAINS(LOWER(body_text),
      r'debited|\\bdebit\\b|\\bdr\\b|withdrawn'
    ) AS is_debit,
    REGEXP_CONTAINS(LOWER(body_text),
      r'credited|\\bcredit\\b|\\bcr\\b|deposited|\\breceived\\b|refund'
    ) AS is_credit,
    REGEXP_CONTAINS(LOWER(body_text), r'\\butr\\b') AS has_utr,
    (
      REGEXP_CONTAINS(body_text, r'@')
      AND REGEXP_CONTAINS(LOWER(body_text), r'\\bupi\\b|@ybl|@paytm|@okhdfc|@okhdfcbank|@ibl|@axl|@sbi')
    ) AS has_upi,
    REGEXP_CONTAINS(LOWER(body_text), r'\\bmerchant\\b|\\bvpa\\b') AS has_merchant,
    REGEXP_CONTAINS(body_text, r'\\d{{1,2}}:\\d{{2}}') AS has_timestamp,
    REGEXP_CONTAINS(body_text, r'https?://|www\\.') AS has_url
  FROM with_bank
),

-- Step 5: Rule-based labeling — mirrors create_rule_based_labels() in bank_account_classifier.py.
-- Also extracts the masked account number last-4 digits.
labeled AS (
  SELECT
    *,
    CASE
      -- Negatives (checked first, in priority order)
      WHEN is_cdsl_sender OR is_nsdl_sender                                                     THEN 0
      WHEN has_demat_keyword                                                                     THEN 0
      WHEN has_promotional_keyword AND NOT has_transaction_keyword                               THEN 0
      WHEN has_service_keyword AND NOT has_transaction_keyword AND NOT sender_in_bank_mapping    THEN 0
      WHEN has_url AND NOT has_transaction_keyword
           AND NOT (sender_in_bank_mapping AND (has_utr OR has_upi))                            THEN 0
      -- Positives (checked next, in priority order)
      WHEN has_utr OR has_upi                                                                    THEN 1
      WHEN (is_debit OR is_credit) AND has_transaction_keyword                                  THEN 1
      WHEN has_merchant AND has_amount                                                           THEN 1
      WHEN has_timestamp AND has_amount AND has_balance_keyword                                 THEN 1
      WHEN sender_in_bank_mapping                                                               THEN 1
      WHEN has_transaction_keyword AND has_amount AND has_timestamp                             THEN 1
      ELSE 0
    END AS is_real_bank,
    -- Extract last 4 digits of masked account number (e.g. "A/C XXXX1234" -> "1234")
    COALESCE(
      REGEXP_EXTRACT(LOWER(body_text), r'(?:a/c|account|ac)\\s*(?:no\\.?)?\\s*[x*]+(\\d{{4}})'),
      REGEXP_EXTRACT(LOWER(body_text), r'(?:a/c|account|ac)\\s*(?:no\\.?)?\\s*(\\d{{4}})[^0-9]')
    ) AS last4
  FROM with_features
),

-- Step 6: Keep only real bank messages with extractable account numbers.
-- Also extracts balance and transaction amount using cascading regex patterns
-- that mirror extract_balance() and extract_amount() in bank_analyzer_hybrid.py.
real_txns AS (
  SELECT
    user_id,
    received_at,
    sender,
    clean_sender,
    bank_name,
    last4,
    body_text,
    -- Balance: 5-pattern cascade matching extract_balance() regex order
    SAFE_CAST(
      REGEXP_REPLACE(
        COALESCE(
          REGEXP_EXTRACT(body_lower, r'(?:a/c|avl|available)\\s+bal\\s+is\\s+(?:rs\\.?|inr)\\s*([\\d,]+\\.?\\d*)'),
          REGEXP_EXTRACT(body_lower, r'balance\\s+as\\s+of\\s+[a-z0-9-]+\\s+rs\\.?\\s*([\\d,]*\\.?[\\d]+)'),
          REGEXP_EXTRACT(body_lower, r'balance\\s+(?:is|:)?\\s*(?:rs\\.?|inr)\\s*([\\d,]+\\.?\\d*)'),
          REGEXP_EXTRACT(body_lower, r'(?:bal|balance|avl\\.?\\s*bal\\.?|available\\.?\\s*bal\\.?)[:\\s]*(?:rs\\.?|inr)?\\s*([\\d,]+\\.?\\d*)'),
          REGEXP_EXTRACT(body_lower, r'(?:rs\\.?|inr)\\s*([\\d,]+\\.?\\d*)\\s*(?:bal|balance)')
        ),
        r',', ''
      )
    AS FLOAT64) AS balance,  -- Capped at 1 crore in downstream CTEs
    -- Transaction amount (with lakh/crore text support)
    COALESCE(
      -- "Rs 1.5 lakh" → 150000
      SAFE_CAST(REGEXP_REPLACE(REGEXP_EXTRACT(LOWER(body_text), r'(?:rs\\.?|inr)\\s*([\\d,]+\\.?\\d*)\\s*(?:lakh|lac|lakhs)'), r',', '') AS FLOAT64) * 100000,
      -- "Rs 2 crore" → 20000000
      SAFE_CAST(REGEXP_REPLACE(REGEXP_EXTRACT(LOWER(body_text), r'(?:rs\\.?|inr)\\s*([\\d,]+\\.?\\d*)\\s*(?:crore|crores|cr\\b)'), r',', '') AS FLOAT64) * 10000000,
      -- Normal: "Rs 1,50,000" → 150000
      SAFE_CAST(REGEXP_REPLACE(COALESCE(
        REGEXP_EXTRACT(body_text, r'(?:Rs\\.?|INR)\\s*([\\d,]+\\.?\\d*)'),
        REGEXP_EXTRACT(body_text, r'([\\d,]+\\.?\\d*)\\s*(?:Rs\\.?|INR)')
      ), r',', '') AS FLOAT64)
    ) AS transaction_amount
  FROM labeled
  WHERE is_real_bank = 1 AND last4 IS NOT NULL
),

-- Step 7: Aggregate per user × account to produce one row per bank account.
aggregated AS (
  SELECT
    user_id,
    CONCAT('XXXX', last4) AS account_number,
    COALESCE(MAX(bank_name), MAX(clean_sender)) AS bank_name,
    -- Latest non-null balance (most recent SMS where balance was extractable)
    -- Balance capped at 1 crore (10M) — higher values are regex misfires on phone/PNR numbers
    ARRAY_AGG(IF(balance <= 10000000, balance, NULL) IGNORE NULLS ORDER BY received_at DESC LIMIT 1)[SAFE_OFFSET(0)] AS latest_balance,
    -- Average balance over last 30 days (null if no balance messages in window)
    AVG(IF(
      received_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 30 DAY) AND balance IS NOT NULL AND balance <= 10000000,
      balance, NULL
    )) AS avg_balance_1m,
    -- Average balance over last 90 days
    AVG(IF(
      received_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 90 DAY) AND balance IS NOT NULL AND balance <= 10000000,
      balance, NULL
    )) AS avg_balance_3m,
    DATE_DIFF(CURRENT_DATE(), DATE(MAX(received_at)), DAY) AS recency_days,
    DATE_DIFF(DATE(MAX(received_at)), DATE(MIN(received_at)), DAY) AS vintage_days,
    COUNT(*) AS total_transactions,
    MAX(received_at) AS processed_through,
    CURRENT_TIMESTAMP() AS processed_at
  FROM real_txns
  GROUP BY user_id, last4
)

SELECT
  user_id,
  account_number,
  bank_name,
  latest_balance,
  avg_balance_1m,
  avg_balance_3m,
  recency_days,
  vintage_days,
  total_transactions,
  processed_through,
  processed_at
FROM aggregated
"""


def build_profile_sql(lookback_months: int = 12) -> str:
    """Build the financial profile SQL — one row per user with all features.

    Shares CTEs parsed → dlt_filtered → with_bank → with_features with build_sql(),
    then adds new CTEs for financial feature detection, salary estimation, and
    profession scoring.
    """

    date_filter = f"\n      AND received_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {lookback_months * 30} DAY)"
    # Build inline bank mapping CTE from BANK_MAPPING dict
    mapping_rows = " UNION ALL\n    ".join(
        f"SELECT '{code}' AS sender_code, '{name}' AS bank_name"
        for code, name in BANK_MAPPING.items()
    )

    return f"""
CREATE OR REPLACE TABLE `{PROFILE_TABLE}`
OPTIONS (
  description = "User financial profiles extracted from SMS. One row per user. Generated by run_bq_pipeline.py."
)
AS

WITH

-- ============================================================
-- BANK SENDER MAPPING (inline — no separate table needed)
-- ============================================================

bank_mapping AS (
    {mapping_rows}
),

-- ============================================================
-- SHARED CTEs
-- ============================================================

parsed AS (
  SELECT
    JSON_VALUE(meta_info, '$.user_id') AS user_id,
    JSON_VALUE(meta_info, '$.message_body') AS body_text,
    received_at,
    COALESCE(
      JSON_VALUE(meta_info, '$.sender'),
      REGEXP_EXTRACT(meta_info, r'"sender"\\s*:\\s*"([^"]+)"')
    ) AS sender
  FROM `{SOURCE_TABLE}`
  WHERE
    meta_info IS NOT NULL
    AND received_at IS NOT NULL{date_filter}
    AND JSON_VALUE(meta_info, '$.message_body') IS NOT NULL
  QUALIFY ROW_NUMBER() OVER (PARTITION BY JSON_VALUE(meta_info, '$.user_id'), JSON_VALUE(meta_info, '$.sms_id') ORDER BY received_at) = 1
),

dlt_filtered AS (
  SELECT
    user_id,
    body_text,
    received_at,
    sender,
    SPLIT(sender, '-')[SAFE_OFFSET(1)] AS clean_sender
  FROM parsed
  WHERE
    sender IS NOT NULL
    AND REGEXP_CONTAINS(sender, r'^[A-Za-z0-9]+-[A-Za-z0-9]+-[A-Za-z0-9]+$')
    AND NOT REGEXP_CONTAINS(sender, r'^\\d+$')
),

with_bank AS (
  SELECT
    d.user_id,
    d.body_text,
    d.received_at,
    d.sender,
    d.clean_sender,
    m.bank_name,
    (m.bank_name IS NOT NULL) AS sender_in_bank_mapping
  FROM dlt_filtered d
  LEFT JOIN bank_mapping m ON d.clean_sender = m.sender_code
),

-- ============================================================
-- EXPANDED FEATURES (existing + new)
-- ============================================================

with_features AS (
  SELECT
    *,
    LOWER(body_text) AS body_lower,

    -- === EXISTING FLAGS ===
    REGEXP_CONTAINS(LOWER(body_text),
      r'debited|credited|withdrawn|deposited|transferred|debit|credit|withdrawal|deposit|transfer|\\bpaid\\b|\\breceived\\b|\\bsent\\b|\\btransaction\\b|\\btxn\\b|\\bdr\\b|\\bcr\\b|payment|spent|purchase|refund|reversed'
    ) AS has_txn,
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\bbal\\b|balance|avl\\s+bal|available\\s+bal|curr\\s+bal|current\\s+balance'
    ) AS has_balance_keyword,
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\brs\\.?\\s*\\d|\\binr\\s*\\d|\\bamount\\b|\\bamt\\b'
    ) AS has_amount,
    REGEXP_CONTAINS(LOWER(body_text),
      r'debited|\\bdebit\\b|\\bdr\\b|withdrawn'
    ) AS is_debit,
    REGEXP_CONTAINS(LOWER(body_text),
      r'credited|\\bcredit\\b|\\bcr\\b|deposited|\\breceived\\b|refund'
    ) AS is_credit,
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\boffer\\b|click\\s+here|apply\\s+(now|for)|cashback|\\brewards\\b|\\bdiscount\\b|\\bsale\\b|upgrade|exclusive|pre-approved|\\beligible\\b|\\bget\\b\\s+(up\\s+to|instant|pre)|\\bavail\\b|\\blimited\\s*(time|period|offer)|\\bcongratulations\\b|\\bcongrats\\b'
    ) AS has_promo,
    REGEXP_CONTAINS(body_text, r'https?://|www\\.') AS has_url,
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\botp\\b|one\\s+time\\s+password|verification\\s+code'
    ) AS has_otp,

    -- === ACCOUNT DETECTION (for balance aggregation) ===
    REGEXP_CONTAINS(LOWER(body_text),
      r'demat|\\bcdsl\\b|\\bnsdl\\b|holdings|\\bshares\\b|\\bequity\\b|portfolio|mutual\\s+fund|securities|\\bbse\\b|\\bnse\\b'
    ) AS has_demat_keyword,
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\butr\\b'
    ) AS has_utr,
    (
      REGEXP_CONTAINS(body_text, r'@')
      AND REGEXP_CONTAINS(LOWER(body_text), r'\\bupi\\b|@ybl|@paytm|@okhdfc|@okhdfcbank|@ibl|@axl|@sbi')
    ) AS has_upi,
    REGEXP_CONTAINS(LOWER(body_text), r'\\bmerchant\\b|\\bvpa\\b') AS has_merchant,
    REGEXP_CONTAINS(body_text, r'\\d{{1,2}}:\\d{{2}}') AS has_timestamp_in_body,
    (LOWER(body_text) LIKE '%cdsl%' OR LOWER(body_text) LIKE '%nsdl%') AS is_demat_sender,
    COALESCE(
      REGEXP_EXTRACT(LOWER(body_text), r'(?:a/c|account|ac)\\s*(?:no\\.?)?\\s*[x*]+(\\d{{4}})'),
      REGEXP_EXTRACT(LOWER(body_text), r'(?:a/c|account|ac)\\s*(?:no\\.?)?\\s*(\\d{{4}})[^0-9]')
    ) AS last4,

    -- === NEW FEATURE FLAGS ===

    -- Salary keyword (includes SAL, remuneration)
    REGEXP_CONTAINS(LOWER(body_text),
      r'salary.*(credited|deposited|received|cr\\b)|(credited|deposited|received).*salary|\\bsal\\b.*(credited|deposited|received|cr\\b)|(credited|deposited|received).*\\bsal\\b|\\bsal[.\\s]*cr\\b|\\bpayroll\\b.*(credit|deposit)|(credit|deposit).*\\bpayroll\\b|\\bwages?\\b.*(credit|deposit)|\\bstipend\\b.*(credit|deposit)|\\brenum\\b|\\bremuneration\\b.*(credit|deposit)|(credit|deposit).*\\bremuneration\\b'
    ) AND NOT REGEXP_CONTAINS(LOWER(body_text),
      r'salary.*not\\s*credited|no\\s*salary|inform.*payroll|update.*salary|verify\\s*salary|leverage.*salary|\\bsale\\b'
    ) AS has_salary,

    -- EMI / Loan
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\bemi\\b|nach.*debit|nach.*dr|auto[\\s-]*debit|loan.*(debit|payment|instalment|installment|repayment)|(debit|payment).*loan|\\binstalment\\b|\\binstallment\\b|loan\\s*(a/?c|account)|(home|personal|car|vehicle|education|gold)\\s*loan'
    ) AS has_emi,

    -- Credit Card
    REGEXP_CONTAINS(LOWER(body_text),
      r'credit\\s*card|card\\s*statement|total\\s*(amount\\s*)?due|minimum\\s*(amount\\s*)?due|(visa|mastercard|rupay)\\s*card|credit.*card.*(used|swipe|spent|purchase|ending)|\\bcc\\s*bill\\b|\\bcard\\s*bill\\b'
    ) AND NOT REGEXP_CONTAINS(LOWER(body_text),
      r'debit\\s*card|atm\\s*card'
    ) AS has_cc,

    -- Investment (with negative filter)
    REGEXP_CONTAINS(LOWER(body_text),
      r'mutual\\s*fund|\\bmf\\b.*(purchase|redeem|switch|invest)|(zerodha|groww|upstox|angel\\s*(one|broking)).*(reported|fund\\s*bal|securities|purchase|redeem|statement|account|folio)|(reported|fund\\s*bal|securities|purchase|redeem|statement|folio).*(zerodha|groww|upstox|angel\\s*(one|broking))|kite\\s*(by|app)|\\bnav\\b.*(fund|units?)|(fund|units?).*\\bnav\\b|\\bfolio\\b.*(purchase|redeem|units)|(fixed|fd)\\s*deposit|(recurring|rd)\\s*deposit|\\bppf\\b|\\bnps\\b|\\bipo\\b.*(apply|allot|refund)|(life|health|term)\\s*insurance\\s*(premium|policy)|(premium|policy).*(life|health|term)\\s*insurance|\\blic\\b.*(premium|policy)|(premium|policy).*\\blic\\b'
    ) AND NOT REGEXP_CONTAINS(LOWER(body_text),
      r'\\bpnr\\b|\\botp\\b|one\\s*time\\s*password|\\bverification\\b|complete\\s*your.*(account|process|kyc)|waiting\\s*to\\s*welcome|download\\s*(the\\s*)?app'
    ) AS has_investment,

    -- SIP (on ALL SMS including OTPs — SIP cancellation OTP = has SIP)
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\bsip\\b'
    ) AND NOT REGEXP_CONTAINS(LOWER(body_text),
      r'\\bsip\\s*(trunk|call)'
    ) AS has_sip,

    -- Mutual Fund Active (NAV, MF houses, brokerage platforms)
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\bnav\\b.*(rs|inr|units?|fund)|\\bmutual\\s*fund\\b|\\bamc\\b|\\bfolio\\b.*\\d|(zerodha|groww|upstox|angel\\s*(one|broking)|kite|coin\\s*by\\s*zerodha|mf\\s*central|mf\\s*utility|cams|karvy|kfintech)|(sbi|hdfc|icici|axis|kotak|nippon|tata|dsp|aditya\\s*birla|motilal|mirae|franklin|uti|pgim|bandhan|edelweiss|canara\\s*robeco|sundaram)\\s*(mutual|mf|fund)|\\bscheme\\b.*(redeem|purchase|switch|units)|\\bunits?\\b.*(allot|redeem|credited|purchase)'
    ) AND NOT REGEXP_CONTAINS(LOWER(body_text),
      r'\\botp\\b|one\\s*time\\s*password|download\\s*(the\\s*)?app|complete\\s*your.*kyc'
    ) AS has_mf_active,

    -- Jar app detection
    REGEXP_CONTAINS(LOWER(body_text),
      r'jargoldonline|jarapp|\\bjar\\b.*gold'
    ) AS has_jar,

    -- Bounce / Payment failure
    REGEXP_CONTAINS(LOWER(body_text),
      r'insufficient\\s*fund|insufficient\\s*bal|nach.*(return|reject|unpaid|dishonour)|(return|reject|unpaid|dishonour).*nach|\\bbounced?\\b|\\bdishonoured?\\b|payment\\s*(returned|rejected|failed)|(debit|emi|auto).*failed|(txn|transaction).*(failed|declined)|unable\\s*to\\s*(debit|process)'
    ) AND NOT REGEXP_CONTAINS(LOWER(body_text),
      r'(will|shall)\\s*be\\s*due|please\\s*maintain\\s*sufficient|ensure\\s*(a\\s*)?sufficient|maintain\\s*sufficient|(will|shall)\\s*be\\s*(deducted|debited)|upcoming\\s*(emi|payment)'
    ) AS has_bounce,

    -- Low Balance / Stress
    REGEXP_CONTAINS(LOWER(body_text),
      r'balance\\s*(is\\s*)?(low|below|less\\s*than)|(low|insufficient)\\s*balance|below\\s*(minimum|required)\\s*(balance|amount)|\\boverdue\\b.*(emi|loan|payment)|(emi|loan|payment).*\\boverdue\\b|penalty.*(late\\s*payment|non.?payment|delay)|(late\\s*payment|non.?payment|delay).*(penalty|charge|fee)'
    ) AS has_low_balance,

    -- EPFO / Provident Fund
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\bepfo\\b|\\bepf\\b|provident\\s*fund|\\bpf\\s*(contribution|credited|deposited|received)\\b|\\buan\\b.*\\d{{12}}|\\bpf\\s*a/?c\\b|employer.*(pf|provident)|\\bpf\\s*balance\\b|passbook.*(epf|pf)|(epf|pf).*passbook|\\btds\\b.*\\bsalary\\b|\\bform\\s*16\\b|\\bform\\s*26as\\b'
    ) AS has_epfo,

    -- Gig Platform
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\bswiggy\\b|\\bzomato\\b|\\bola\\b|\\buber\\b|\\bdunzo\\b|\\brapido\\b|\\burban\\s*company\\b|\\bporter\\b|\\bbigbasket\\b|\\bblinkit\\b|\\binstamart\\b|\\bzepto\\b'
    ) AS has_gig,

    -- Food Delivery Apps (Swiggy always food, plus Zomato, EatClub, EatSure, Swish, Bistro)
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\bswiggy\\b|\\bzomato\\b|\\beat\\s*club\\b|\\beat\\s*sure\\b|\\bswish\\b|\\bbistro\\b'
    ) AS has_food_delivery,

    -- Quick Commerce Apps (Instamart, Blinkit, Zepto, BigBasket, JioMart, Dunzo)
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\binstamart\\b|\\bblinkit\\b|\\bzepto\\b|\\bbigbasket\\b|\\bjiomart\\b|\\bjio\\s*mart\\b|\\bdunzo\\b'
    ) AS has_quick_commerce,

    -- E-commerce Apps (Amazon, Flipkart, Myntra, Meesho, Ajio, Nykaa, Snapdeal, Amazon Pay)
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\bamazon\\b|\\bflipkart\\b|\\bmyntra\\b|\\bmeesho\\b|\\bajio\\b|\\bnykaa\\b|\\bsnapdeal\\b|\\bamazonpay\\b|\\bamazon\\s*pay\\b'
    ) AS has_ecommerce,

    -- Business Keywords (GST expanded — catches GSTN, GSTR, GSTIN numbers)
    REGEXP_CONTAINS(LOWER(body_text),
      r'\\bgst[\\s-]*(payment|return|filing|challan|credit|input|output|liability|filed|file|r3b|r1|r2a|r9)\\b|\\bgstr\\d*[a-z]?\\b|\\bgstin\\b|\\bgstn\\b|\\d{{2}}[a-z]{{5}}\\d{{4}}[a-z]\\d[a-z\\d]{{2}}|\\bbulk\\s*transfer\\b|\\bcurrent\\s*a/?c\\b.*(credited|debited|balance)|(credited|debited|balance).*\\bcurrent\\s*a/?c\\b|\\btrade\\s*credit\\b|\\bvendor\\s*payment\\b|\\bsupplier\\s*payment\\b|\\bmerchant\\s*settlement\\b|\\bsettlement\\s*credit\\b|\\bpayout\\b.*(credited|processed)'
    ) AS has_biz,

    -- Refund (to exclude from gig credits)
    REGEXP_CONTAINS(LOWER(body_text),
      r'refund|refunded|initiated.*refund'
    ) AS is_refund,

    -- Real bank transaction marker
    REGEXP_CONTAINS(LOWER(body_text),
      r'(a/?c|acct?|account)\\s*(no\\.?\\s*)?(xx|\\*{{2,3}})\\w+|\\bupi\\s*(ref|:)|\\bneft\\b|\\bimps\\b|\\brtgs\\b|\\butr\\b\\s*\\w+|\\bavl\\.?bal|avail\\.?\\s*bal|total\\s*(avail|bal)'
    ) AS is_real_bank_txn,

    -- Extract transaction amount (with lakh/crore text support)
    COALESCE(
      -- "Rs 1.5 lakh" → 150000
      SAFE_CAST(REGEXP_REPLACE(REGEXP_EXTRACT(LOWER(body_text), r'(?:rs\\.?|inr)\\s*([\\d,]+\\.?\\d*)\\s*(?:lakh|lac|lakhs)'), r',', '') AS FLOAT64) * 100000,
      -- "Rs 2 crore" → 20000000
      SAFE_CAST(REGEXP_REPLACE(REGEXP_EXTRACT(LOWER(body_text), r'(?:rs\\.?|inr)\\s*([\\d,]+\\.?\\d*)\\s*(?:crore|crores|cr\\b)'), r',', '') AS FLOAT64) * 10000000,
      -- Normal: "Rs 1,50,000" → 150000
      SAFE_CAST(REGEXP_REPLACE(COALESCE(
        REGEXP_EXTRACT(body_text, r'(?:Rs\\.?|INR)\\s*([\\d,]+\\.?\\d*)'),
        REGEXP_EXTRACT(body_text, r'([\\d,]+\\.?\\d*)\\s*(?:Rs\\.?|INR)')
      ), r',', '') AS FLOAT64)
    ) AS txn_amount,

    -- Extract balance
    SAFE_CAST(
      REGEXP_REPLACE(
        COALESCE(
          REGEXP_EXTRACT(LOWER(body_text), r'(?:a/c|avl|available)\\s+bal\\s+is\\s+(?:rs\\.?|inr)\\s*([\\d,]+\\.?\\d*)'),
          REGEXP_EXTRACT(LOWER(body_text), r'balance\\s+(?:is|:)?\\s*(?:rs\\.?|inr)\\s*([\\d,]+\\.?\\d*)'),
          REGEXP_EXTRACT(LOWER(body_text), r'(?:bal|balance|avl\\.?\\s*bal\\.?|available\\.?\\s*bal\\.?)[:\\s]*(?:rs\\.?|inr)?\\s*([\\d,]+\\.?\\d*)'),
          REGEXP_EXTRACT(LOWER(body_text), r'(?:rs\\.?|inr)\\s*([\\d,]+\\.?\\d*)\\s*(?:bal|balance)')
        ),
        r',', ''
      )
    AS FLOAT64) AS balance

  FROM with_bank
),

-- ============================================================
-- SMS CLASSIFICATION (account-aware credit/debit)
-- For SMS with both "debited" and "credited" keywords,
-- determines credit/debit by checking which keyword is
-- associated with the user's own account (last4).
-- Falls back to original keyword matching if proximity
-- can't determine the answer (no SMS dropped).
-- ============================================================

classified AS (
  SELECT
    * EXCEPT(is_credit, is_debit),

    -- Account-aware debit: if SMS has both keywords, check if
    -- user's account (last4) appears near "debited"
    CASE
      WHEN is_debit AND is_credit AND last4 IS NOT NULL THEN
        CASE
          -- User's account near "debited" → confirmed debit
          WHEN REGEXP_CONTAINS(LOWER(body_text), CONCAT(r'(?:debited|debit|dr).{{0,50}}[x*]+', last4))
            OR REGEXP_CONTAINS(LOWER(body_text), CONCAT(r'[x*]+', last4, r'.{{0,50}}(?:debited|debit)'))
            THEN TRUE
          -- User's account near "credited" but NOT near "debited" → not a debit
          WHEN REGEXP_CONTAINS(LOWER(body_text), CONCAT(r'(?:credited|credit|cr).{{0,50}}[x*]+', last4))
            OR REGEXP_CONTAINS(LOWER(body_text), CONCAT(r'[x*]+', last4, r'.{{0,50}}(?:credited|credit)'))
            THEN FALSE
          -- Can't determine → keep original keyword match (no drop)
          ELSE is_debit
        END
      ELSE is_debit
    END AS is_debit,

    -- Account-aware credit: if SMS has both keywords, check if
    -- user's account (last4) appears near "credited"
    CASE
      WHEN is_debit AND is_credit AND last4 IS NOT NULL THEN
        CASE
          -- User's account near "credited" → confirmed credit
          WHEN REGEXP_CONTAINS(LOWER(body_text), CONCAT(r'(?:credited|credit|cr).{{0,50}}[x*]+', last4))
            OR REGEXP_CONTAINS(LOWER(body_text), CONCAT(r'[x*]+', last4, r'.{{0,50}}(?:credited|is\\s+credited|credit)'))
            THEN TRUE
          -- User's account near "debited" but NOT near "credited" → not a credit
          WHEN REGEXP_CONTAINS(LOWER(body_text), CONCAT(r'(?:debited|debit|dr).{{0,50}}[x*]+', last4))
            OR REGEXP_CONTAINS(LOWER(body_text), CONCAT(r'[x*]+', last4, r'.{{0,50}}(?:debited|debit)'))
            THEN FALSE
          -- Can't determine → keep original keyword match (no drop)
          ELSE is_credit
        END
      ELSE is_credit
    END AS is_credit,

    CASE
      WHEN has_bounce THEN 'BOUNCE'
      WHEN has_low_balance AND NOT has_txn THEN 'LOW_BALANCE'
      WHEN has_salary AND is_credit THEN 'SALARY_CREDIT'
      WHEN has_emi AND has_txn AND is_debit THEN 'EMI_PAYMENT'
      WHEN has_cc AND has_txn THEN 'CC_TXN'
      WHEN has_investment THEN 'INVESTMENT'
      WHEN has_emi AND has_promo THEN 'LOAN_PROMO'
      ELSE NULL
    END AS sms_type
  FROM with_features
),

-- ============================================================
-- SELF-TRANSFER DETECTION
-- Collects all accounts per user, then flags credit SMS whose
-- body mentions another of the user's own accounts.
-- ============================================================

user_accounts AS (
  SELECT user_id, last4
  FROM classified
  WHERE last4 IS NOT NULL
  GROUP BY user_id, last4
),

with_self_transfer AS (
  SELECT
    c.*,
    EXISTS(
      SELECT 1 FROM user_accounts ua
      WHERE ua.user_id = c.user_id
        AND ua.last4 != c.last4
        AND REGEXP_CONTAINS(LOWER(c.body_text), CONCAT(r'[x*]+', ua.last4))
    ) AND c.is_credit AND c.last4 IS NOT NULL AS is_self_transfer
  FROM classified c
),

-- ============================================================
-- ACCOUNT AGGREGATION (per user → accounts array + total balance)
-- ============================================================

-- Rule-based bank SMS detection (same logic as balance pipeline)
real_bank_sms AS (
  SELECT *
  FROM with_self_transfer
  WHERE
    last4 IS NOT NULL
    AND NOT has_demat_keyword
    AND NOT is_demat_sender
    AND (
      has_utr OR has_upi
      OR ((is_debit OR is_credit) AND has_txn)
      OR (has_merchant AND has_amount)
      OR (has_timestamp_in_body AND has_amount AND has_balance_keyword)
      OR sender_in_bank_mapping
      OR (has_txn AND has_amount AND has_timestamp_in_body)
    )
    AND NOT (has_promo AND NOT has_txn)
    AND NOT (has_otp AND NOT has_txn AND NOT sender_in_bank_mapping)
    AND NOT (has_url AND NOT has_txn AND NOT (sender_in_bank_mapping AND (has_utr OR has_upi)))
),

account_agg AS (
  SELECT
    user_id,
    ARRAY_AGG(
      STRUCT(
        CONCAT('XXXX', last4) AS account,
        COALESCE(bank_name, clean_sender) AS bank,
        latest_bal AS balance
      )
    ) AS accounts,
    SUM(COALESCE(latest_bal, 0)) AS total_balance,
    COUNT(DISTINCT last4) AS account_count
  FROM (
    SELECT
      user_id,
      last4,
      MAX(bank_name) AS bank_name,
      MAX(clean_sender) AS clean_sender,
      ARRAY_AGG(IF(balance <= 10000000, balance, NULL) IGNORE NULLS ORDER BY received_at DESC LIMIT 1)[SAFE_OFFSET(0)] AS latest_bal
    FROM real_bank_sms
    GROUP BY user_id, last4
  )
  GROUP BY user_id
),

-- ============================================================
-- SALARY DETECTION (day-of-month pattern in pure SQL)
-- ============================================================

-- Step 1: Real bank credits >= 5K (not promos, has account/UPI/NEFT ref)
salary_credits AS (
  SELECT
    user_id,
    sender,
    txn_amount,
    CAST(ROUND(txn_amount / 4000) AS INT64) * 4000 AS rounded_amount,  -- ±2K tolerance (4K buckets)
    DATE(received_at) AS credit_date,
    EXTRACT(DAY FROM received_at) AS day_of_month
  FROM with_self_transfer
  WHERE
    is_credit
    AND NOT is_self_transfer
    AND txn_amount >= 5000
    AND has_txn
    AND NOT has_promo
    AND NOT has_emi
    AND NOT has_cc
    AND is_real_bank_txn
    AND NOT is_refund
),

-- Step 2: Compute gap (in days) to previous credit of same sender + rounded amount
salary_gaps AS (
  SELECT *,
    DATE_DIFF(credit_date, LAG(credit_date) OVER (
      PARTITION BY user_id, sender, rounded_amount ORDER BY credit_date
    ), DAY) AS days_since_prev
  FROM salary_credits
),

-- Step 3: Group by user + sender + rounded amount, require monthly-interval gaps (27-33 days)
-- Same sender = same employer/bank. Different senders can't form a salary pattern.
salary_candidates AS (
  SELECT
    user_id,
    sender,
    rounded_amount,
    COUNTIF(days_since_prev BETWEEN 27 AND 33) AS monthly_gap_count,
    AVG(day_of_month) AS avg_day,
    STDDEV_POP(day_of_month) AS day_stddev,
    AVG(txn_amount) AS avg_amount
  FROM salary_gaps
  GROUP BY user_id, sender, rounded_amount
  HAVING COUNTIF(days_since_prev BETWEEN 27 AND 33) >= 2  -- 2+ monthly gaps = 3+ payments
),

-- Step 4: Pick best candidate per user (most monthly gaps, then tightest pattern)
best_salary AS (
  SELECT
    user_id,
    CAST(ROUND(avg_amount) AS INT64) AS est_monthly_income,
    CAST(ROUND(avg_day) AS INT64) AS salary_day_of_month,
    day_stddev,
    monthly_gap_count + 1 AS occurrences,
    monthly_gap_count AS distinct_months
  FROM (
    SELECT *,
      ROW_NUMBER() OVER (
        PARTITION BY user_id
        ORDER BY
          monthly_gap_count DESC,   -- More monthly gaps = stronger signal
          day_stddev ASC,            -- Then tightest day pattern
          avg_amount DESC            -- Then highest amount
      ) AS rn
    FROM salary_candidates
  )
  WHERE rn = 1
),

-- ============================================================
-- FEATURE AGGREGATION (per user)
-- ============================================================

feature_agg AS (
  SELECT
    user_id,

    -- Profession signals
    COUNTIF(has_salary AND is_credit AND txn_amount > 5000) AS salary_credit_count,
    COUNTIF(has_epfo) AS epfo_count,
    -- GST: real GST signals (not promos)
    COUNTIF(has_biz AND NOT has_promo) AS gst_txn_count,

    -- Credit counts (real bank txns only, capped at 10L, excluding EMI/loan disbursements)
    COUNTIF(is_credit AND NOT is_self_transfer AND has_txn AND NOT has_promo AND NOT has_emi AND is_real_bank_txn AND txn_amount > 2000 AND txn_amount <= 1000000) AS large_credit_count,
    COUNTIF(is_credit AND NOT is_self_transfer AND has_txn AND NOT has_promo AND NOT has_emi AND is_real_bank_txn AND txn_amount BETWEEN 500 AND 2000) AS medium_credit_count,
    COUNTIF(is_credit AND NOT is_self_transfer AND has_txn AND NOT has_promo AND NOT has_emi AND is_real_bank_txn AND txn_amount > 0 AND txn_amount < 500) AS small_credit_count,
    COUNTIF(is_credit AND NOT is_self_transfer AND has_txn AND NOT has_promo AND NOT has_emi AND is_real_bank_txn AND txn_amount > 0 AND txn_amount <= 1000000) AS total_credit_count,

    -- Credit volume (real bank txns only, capped at 10L per txn, excluding EMI/loan)
    SUM(IF(is_credit AND NOT is_self_transfer AND has_txn AND NOT has_promo AND NOT has_emi AND is_real_bank_txn AND txn_amount > 0 AND txn_amount <= 1000000, txn_amount, 0)) AS total_credit_amount,

    COUNTIF(has_txn) AS total_txn_count,

    -- EMI (includes reminders — "EMI due", "instalment scheduled")
    COUNTIF(has_emi AND txn_amount > 0 AND NOT has_promo) AS emi_payment_count,
    COUNT(DISTINCT IF(has_emi AND txn_amount > 0 AND NOT has_promo, CAST(ROUND(txn_amount) AS INT64), NULL)) AS active_loan_count,
    SUM(DISTINCT IF(has_emi AND txn_amount > 0 AND NOT has_promo, CAST(ROUND(txn_amount) AS INT64), NULL)) AS emi_burden_monthly,

    -- Credit Card (excluding promos)
    COUNTIF(has_cc AND has_txn AND NOT has_promo) > 0 AS has_credit_card,

    -- Investment / SIP (excluding promos)
    COUNTIF(has_investment AND NOT has_promo) > 0 AS is_investor,
    COUNTIF(has_sip AND NOT has_promo) > 0 AS has_sip_flag,
    COUNTIF(has_mf_active AND NOT has_promo) > 0 AS is_mf_active,

    -- MF Platforms detected (comma-separated names)
    NULLIF(ARRAY_TO_STRING(ARRAY_CONCAT(
      IF(COUNTIF(REGEXP_CONTAINS(LOWER(body_text), r'\\bgroww\\b') AND NOT has_promo) > 0, ['Groww'], []),
      IF(COUNTIF(REGEXP_CONTAINS(LOWER(body_text), r'zerodha|\\bkite\\b') AND NOT has_promo) > 0, ['Zerodha'], []),
      IF(COUNTIF(REGEXP_CONTAINS(LOWER(body_text), r'upstox') AND NOT has_promo) > 0, ['Upstox'], []),
      IF(COUNTIF(REGEXP_CONTAINS(LOWER(body_text), r'angel\\s*(one|broking)') AND NOT has_promo) > 0, ['AngelOne'], []),
      IF(COUNTIF(REGEXP_CONTAINS(LOWER(body_text), r'5\\s*paisa') AND NOT has_promo) > 0, ['5Paisa'], []),
      IF(COUNTIF(REGEXP_CONTAINS(LOWER(body_text), r'\\bdhan\\b') AND NOT has_promo) > 0, ['Dhan'], []),
      IF(COUNTIF(REGEXP_CONTAINS(LOWER(body_text), r'indmoney|ind\\s*money') AND NOT has_promo) > 0, ['INDMoney'], []),
      IF(COUNTIF(REGEXP_CONTAINS(LOWER(body_text), r'et\\s*money|etmoney') AND NOT has_promo) > 0, ['ET Money'], []),
      IF(COUNTIF(REGEXP_CONTAINS(LOWER(body_text), r'\\bcams\\b') AND NOT has_promo) > 0, ['CAMS'], []),
      IF(COUNTIF(REGEXP_CONTAINS(LOWER(body_text), r'kfintech') AND NOT has_promo) > 0, ['KFintech'], []),
      IF(COUNTIF(REGEXP_CONTAINS(LOWER(body_text), r'\\bcoin\\b.*zerodha') AND NOT has_promo) > 0, ['Coin'], [])
    ), ', '), '') AS mf_platforms,

    -- Stress (real bank txns only)
    COUNTIF(has_bounce AND is_real_bank_txn) AS bounce_count,
    COUNTIF(has_low_balance AND is_real_bank_txn) > 0 AS has_low_balance_alerts,

    -- Jar (excluding promos)
    COUNTIF(has_jar AND NOT has_promo) > 0 AS has_jar,

    -- EPFO
    COUNTIF(has_epfo) > 0 AS epfo_pf_detected,

    -- App usage (no promo filter — even promos indicate account ownership)
    COUNTIF(has_gig AND NOT has_promo) > 0 AS has_gig_platform,
    COUNTIF(has_food_delivery) > 0 AS has_food_delivery,
    COUNTIF(has_quick_commerce) > 0 AS has_quick_commerce,
    COUNTIF(has_ecommerce) > 0 AS has_ecommerce,

    -- Anti-money-mule: how many distinct days had credits (salaried = 1-2, mule = 20+)
    COUNT(DISTINCT IF(is_credit AND NOT is_self_transfer AND has_txn AND NOT has_promo AND is_real_bank_txn AND txn_amount > 0,
      DATE(received_at), NULL)) AS distinct_credit_days,

    -- Meta
    DATE_DIFF(DATE(MAX(received_at)), DATE(MIN(received_at)), DAY) AS data_span_days,
    COUNT(*) AS sms_analyzed,

    -- Spend estimation (real bank txns only, excluding EMI, capped at 10L per txn)
    SUM(IF(is_debit AND has_txn AND NOT has_promo AND NOT has_emi AND is_real_bank_txn AND txn_amount > 0 AND txn_amount <= 1000000, txn_amount, 0)) AS total_debit_amount,
    DATE_DIFF(DATE(MAX(received_at)), DATE(MIN(received_at)), DAY) / 30.0 AS months_span

  FROM with_self_transfer
  GROUP BY user_id
),


-- ============================================================
-- PROFESSION: PRIORITY-BASED + VOLUME×TICKET MATRIX
-- ============================================================

scored AS (
  SELECT
    f.*,
    s.est_monthly_income,
    s.salary_day_of_month

  FROM feature_agg f
  LEFT JOIN best_salary s ON f.user_id = s.user_id
),

-- ============================================================
-- FINAL PROFILE (priority chain + business size matrix)
-- ============================================================

user_profile AS (
  SELECT
    user_id,

    -- Priority-based profession classification
    -- All credit thresholds normalized to per-30-day rates so classification
    -- works regardless of data window (15 days, 30 days, 12 months).
    -- GST/EPFO stay absolute — keyword signals are meaningful at any span.
    CASE
      -- P1: EPFO/PF/UAN → salaried (2+ to confirm pattern)
      WHEN epfo_count >= 2 THEN 'salaried'
      -- P2: 5+ GST signals → large_business (overrides salaried)
      WHEN gst_txn_count >= 5 THEN 'large_business'
      -- P3: Salary keyword in credit SMS → salaried (explicit signal, no guards needed)
      WHEN salary_credit_count > 0 THEN 'salaried'
      -- P4: Business sizing by credit RATE (per 30 days)
      WHEN gst_txn_count >= 2 THEN 'large_business'
      WHEN large_credit_count * 30.0 / GREATEST(data_span_days, 1) >= 50 THEN 'large_business'
      WHEN large_credit_count * 30.0 / GREATEST(data_span_days, 1) >= 15 THEN 'medium_business'
      WHEN large_credit_count * 30.0 / GREATEST(data_span_days, 1) >= 5
           AND medium_credit_count * 30.0 / GREATEST(data_span_days, 1) >= 10 THEN 'medium_business'
      -- P5: Monthly credit pattern → salaried (same sender + same amount + 27-33 day gaps)
      -- Guard uses large_credit_count (>₹2K) — small UPI splits don't count
      WHEN est_monthly_income IS NOT NULL
           AND large_credit_count * 30.0 / GREATEST(data_span_days, 1) <= 20
           AND distinct_credit_days * 30.0 / GREATEST(data_span_days, 1) <= 20 THEN 'salaried'
      -- P6: Remaining credit activity → small_business
      WHEN large_credit_count >= 1 OR medium_credit_count >= 5 THEN 'small_business'
      WHEN total_credit_count > 0 THEN 'small_business'
      -- P7: No signals
      ELSE 'unknown'
    END AS profession,

    -- Income / Spend
    est_monthly_income,
    salary_day_of_month,
    IF(months_span > 0, CAST(ROUND(total_debit_amount / months_span) AS INT64), NULL) AS est_monthly_spend,

    -- EMI / Loans
    emi_payment_count > 0 AS has_emi_or_loan,
    active_loan_count,
    CAST(emi_burden_monthly AS INT64) AS emi_burden_monthly,

    -- Credit Card
    has_credit_card,

    -- Investments
    is_investor,
    has_sip_flag AS has_sip,
    is_mf_active,
    mf_platforms,
    has_jar,

    -- Stress
    bounce_count,
    has_low_balance_alerts,

    -- Signals
    epfo_pf_detected,

    -- App usage
    has_gig_platform,
    has_food_delivery,
    has_quick_commerce,
    has_ecommerce,
    salary_credit_count AS salary_sms_count,
    gst_txn_count,

    -- Raw feature counts (intermediate data)
    large_credit_count,
    medium_credit_count,
    small_credit_count,
    total_credit_count,
    total_credit_amount,
    epfo_count,
    total_txn_count,
    emi_payment_count,
    total_debit_amount,
    months_span,
    distinct_credit_days,

    -- Meta
    data_span_days,
    sms_analyzed,
    CURRENT_TIMESTAMP() AS processed_at

  FROM scored
)

SELECT p.*, a.accounts, a.total_balance, a.account_count
FROM user_profile p
LEFT JOIN account_agg a ON p.user_id = a.user_id
"""


def run_pipeline(dry_run: bool = False, lookback_months: int = 12,
                 ) -> None:
    client = bigquery.Client(project=PROJECT)

    sql = build_profile_sql(lookback_months=lookback_months)
    print(f"\n{'='*60}")
    print(f"  SMS Financial Profile Pipeline {'(DRY RUN)' if dry_run else ''}")
    print(f"{'='*60}")
    print(f"  Source   : {SOURCE_TABLE}")
    print(f"  Output   : {PROFILE_TABLE}")
    print(f"  Lookback : {lookback_months} months\n")

    job_config = bigquery.QueryJobConfig(dry_run=dry_run, use_query_cache=not dry_run)
    start = time.time()
    job = client.query(sql, job_config=job_config)

    if dry_run:
        gb_scanned = job.total_bytes_processed / 1e9
        cost = (job.total_bytes_processed / 1e12) * 5
        print(f"  [DRY RUN] Scan: {gb_scanned:.1f} GB | Cost: ${cost:.2f}")
    else:
        print(f"  Job: {job.job_id}")
        print(f"  Waiting...")
        job.result()
        elapsed = time.time() - start
        gb = (job.total_bytes_processed or 0) / 1e9
        cost = ((job.total_bytes_processed or 0) / 1e12) * 5
        print(f"  Done in {elapsed/60:.1f} min | {gb:.1f} GB | ${cost:.2f}")
        count_job = client.query(f"SELECT COUNT(*) AS n FROM `{PROFILE_TABLE}`")
        rows = list(count_job.result())[0].n
        print(f"  Rows: {rows:,} users profiled")

    print(f"\n{'='*60}")
    print(f"  Output : {PROFILE_TABLE}")
    print(f"{'='*60}")


def main() -> None:
    parser = argparse.ArgumentParser(description="SMS financial profile pipeline via BigQuery")
    parser.add_argument("--dry-run", action="store_true", help="Estimate bytes/cost without running")
    parser.add_argument("--lookback-months", type=int, default=12,
                        help="How many months of SMS history to scan (default: 12). "
                             "Uses received_at partition pruning — lower = cheaper.")
    args = parser.parse_args()

    run_pipeline(
        dry_run=args.dry_run,
        lookback_months=args.lookback_months,
    )


if __name__ == "__main__":
    main()
