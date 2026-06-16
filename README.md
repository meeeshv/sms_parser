# SMS Parser - Bank Account Detection Pipeline

A machine learning pipeline that reads raw bank SMS messages, extracts structured financial information, and classifies real bank accounts from noise (OTPs, promotions, demat accounts, etc.).

---

## Table of Contents

1. [Problem Statement](#problem-statement)
2. [Project Structure](#project-structure)
3. [Complete Pipeline - Step by Step](#complete-pipeline---step-by-step)
4. [Data Source](#data-source)
5. [Step 1 - Sender Filtering](#step-1---sender-filtering)
6. [Step 2 - Account Number Extraction](#step-2---account-number-extraction)
7. [Step 3 - Feature Engineering](#step-3---feature-engineering)
8. [Step 4 - ML Classification (Labeling Strategy)](#step-4---ml-classification-labeling-strategy)
9. [Step 5 - Model Training](#step-5---model-training)
10. [Step 6 - Date and Amount Extraction](#step-6---date-and-amount-extraction)
11. [Model Performance](#model-performance)
12. [Output](#output)
13. [How to Explain This as a Data Science Project](#how-to-explain-this-as-a-data-science-project)

---

## Problem Statement

Indian banks send SMS alerts for every transaction. A user's phone has hundreds of such messages mixed with:
- OTP messages
- Promotional offers
- Demat/investment account alerts (CDSL, NSDL)
- Loan repayment alerts
- Credit card alerts

**Goal**: Given a raw dump of all SMS messages for a user, automatically identify which messages are genuine bank account transactions, extract the account numbers, amounts, dates, and classify the type - so we can build a financial profile of the user.

---

## Project Structure

```
sms_parser/
|
|-- bank_analyzer_hybrid.py         # Main script — runs the full pipeline
|-- bank_account_classifier.py      # ML model (XGBoost) for classification
|-- feature_engineering.py          # Feature extraction from SMS text (44 features)
|-- enhanced_account_extraction.py  # Regex to find A/C numbers in SMS
|-- enhanced_date_extraction.py     # Extract transaction dates (multiple formats)
|-- enhanced_amount_extraction.py   # Extract rupee amounts (Rs., INR)
|-- train_universal_model.py        # Full retrain on all data (use after BANK_MAPPING changes)
|-- train_incremental_model.py      # Retrain with new user data added
|-- train_new_model.py              # Train on new dataset only (without old data)
|-- tune_hyperparameters.py         # Hyperparameter search for XGBoost
|-- INCREMENTAL_TRAINING_GUIDE.md   # Guide for adding new training data
|-- requirements.txt                # Python dependencies
|-- models/
|   |-- universal_bank_classifier.pkl   # Active production model (updated Mar 2026)
|   `-- classifier_latest.pkl           # Previous model snapshot
`-- universal_model_report.txt          # Latest training report with metrics
```

---

## Complete Pipeline - Step by Step

```
Raw SMS CSV
    |
    v
[Step 1] Sender Filtering
    |  - Parse JSON metadata to get sender ID
    |  - Keep only DLT-format senders (XX-SENDERID-YY)
    |  - Drop phone numbers and invalid senders
    v
[Step 2] Account Number Extraction
    |  - Regex patterns: A/C XXXX1234, Account No. ****5678
    |  - Filter out CRN/reference numbers
    |  - Filter out loan accounts
    v
[Step 3] Feature Engineering
    |  - 25+ numeric features per SMS
    |  - Keyword flags, pattern flags, sender context
    v
[Step 4] Rule-Based Labeling (Training Labels)
    |  - Heuristic rules to label: 1 = real bank, 0 = false positive
    |  - Used to create training data (no manual labeling needed)
    v
[Step 5] XGBoost Classifier
    |  - Trained on rule-based labels
    |  - 80/20 train-test split
    |  - 99.9% accuracy on 15,088 transactions
    v
[Step 6] Extract Metadata
    |  - Transaction date (DateExtractor)
    |  - Transaction amount (extract_amount)
    |  - Debit/Credit type
    v
Output: Structured bank account data (CSV + Excel + JSON)
```

---

## Data Source

**Input CSV columns:**

| Column | Description |
|--------|-------------|
| `user_id` | Unique identifier for the user |
| `body_text` | The raw SMS text |
| `meta_info` | JSON string containing `sender` (e.g. `AD-HDFCBK-XX`) |
| `received_at` | Timestamp when SMS was received |

**Training data:**
- 2 CSV files: `transactions.csv` + `investmentdb_transactions_000000000000.csv`
- 15,088 total transactions (after deduplication)
- 9,020 unique users

---

## Step 1 - Sender Filtering

**File:** `bank_analyzer_hybrid.py` (steps 1-2)

Indian banks register a DLT (Distributed Ledger Technology) sender ID with TRAI. These follow the format:

```
AD-HDFCBK-XX
^  ^       ^
|  |       -- Telecom circle or random suffix
|  -- The actual bank sender code (6 chars)
-- Message type: AD=advertising, BK=banking, etc.
```

**Filtering logic:**
```python
# Keep only senders with exactly 2 hyphens
df = df[df['sender'].str.count('-') == 2]

# Extract the middle part: AD-HDFCBK-XX -> HDFCBK
df['clean_sender'] = df['sender'].apply(lambda x: x.split('-')[1])

# Drop phone numbers (purely numeric senders)
df = df[~df['sender'].str.match(r'^[+0-9]+$')]
```

A `BANK_MAPPING` dictionary (150 entries) maps sender codes to bank names:
```python
BANK_MAPPING = {
    "HDFCBK": "HDFC Bank",
    "SBIBNK": "State Bank of India",
    "ICICIT": "ICICI Bank",
    "AXISBK": "Axis Bank",
    "CENTBK": "Central Bank of India",   # added Mar 2026
    "BDNSMS": "Bandhan Bank",            # added Mar 2026
    "IOBCHN": "Indian Overseas Bank",    # added Mar 2026
    # ... 150 total
}
```

> **Note:** `bank_analyzer_hybrid.py` is the single source of truth for `BANK_MAPPING`.
> `master_profile_builder.py` (root) must be kept in sync — both have 150 senders.
> After any BANK_MAPPING change, retrain using `train_universal_model.py`.

---

## Step 2 - Account Number Extraction

**File:** `enhanced_account_extraction.py`

Banks mask account numbers in SMS in various ways:

```
A/C XXXX1234
Account No. ****5678
a/c no. XX9012
Acnt: XXXX3456
```

**Regex patterns used:**
```python
patterns_masked = [
    r'a/c\s*(?:no\.?|number)?\s*[x*]+(\d{4})',    # A/C XXXX1234
    r'account\s*(?:no\.?|number)?\s*[x*]+(\d{4})', # Account XXXX1234
    r'ac\s*(?:no\.?|number)?\s*[x*]+(\d{4})',       # AC XXXX1234
]

patterns_full = [
    r'a/c\s*(?:no\.?|number)?\s*(\d{8,18})',        # Full account number
]
```

All account numbers are normalized to `XXXX{last4digits}` format for consistency.

**Additional filters:**
- `is_likely_crn_or_reference()` - removes CRN, reference numbers, UTR numbers
- `is_likely_loan_account()` - removes loan EMI messages (we want savings/current accounts only)

---

## Step 3 - Feature Engineering

**File:** `feature_engineering.py` | **Class:** `BankAccountFeatureExtractor`

This is the heart of the ML pipeline. Each SMS is converted into a 25-feature numeric vector.

### Feature Categories

**1. Basic Text Stats**

| Feature | Description |
|---------|-------------|
| `text_length` | Total characters in SMS |
| `word_count` | Number of words |

**2. Positive Signal Keywords** (presence = more likely real transaction)

| Feature | Keywords Checked |
|---------|-----------------|
| `has_transaction_keyword` | debited, credited, withdrawn, transferred, paid, dr, cr, txn, payment, refund |
| `has_balance_keyword` | bal, balance, avl bal, curr bal, a/c bal |
| `has_amount` | rs, rs., inr, rupees, amt |
| `transaction_keyword_count` | Count of transaction keywords found |
| `balance_keyword_count` | Count of balance keywords found |

**3. Negative Signal Keywords** (presence = likely NOT a real transaction)

| Feature | Keywords Checked |
|---------|-----------------|
| `has_demat_keyword` | demat, cdsl, nsdl, holdings, shares, equity, portfolio, mutual fund |
| `has_promotional_keyword` | offer, click here, cashback, rewards, discount, pre-approved |
| `has_service_keyword` | otp, one time password, kyc, mpin, verification code, login |

**4. Pattern Detection**

| Feature | How Detected |
|---------|-------------|
| `has_timestamp` | Regex: `\d{1,2}:\d{2}` |
| `has_date` | Regex: DD-MM-YY or DD Jan format |
| `has_utr` | Checks for "utr" string |
| `has_ref_no` | Checks for "ref no", "txn id", "reference" |
| `has_url` | Regex: `http://` or `www.` |

**5. Transaction Type**

| Feature | Keywords |
|---------|---------|
| `is_debit` | debit, dr, withdrawn, sent, spent, paid |
| `is_credit` | credit, cr, deposit, received, refund |

**6. UPI / Merchant Context**

| Feature | How Detected |
|---------|-------------|
| `has_merchant` | "merchant", "vpa", "at ", "to " |
| `has_upi` | "@" + "upi"/"@ybl"/"@paytm"/"@okhdfc" |

**7. Sender Context**

| Feature | Description |
|---------|-------------|
| `sender_in_bank_mapping` | Is this sender in our 100+ bank mapping? |
| `is_cdsl_sender` | Is sender from CDSL (demat, not bank)? |
| `is_nsdl_sender` | Is sender from NSDL? |
| `is_unknown_fintech` | Unknown sender with "pay" or "fin" in name? |

**8. Amount Structure**

| Feature | Description |
|---------|-------------|
| `amount_has_decimals` | Does Rs.500.00 have decimal? (real transactions usually do) |
| `amount_has_commas` | Does Rs.1,00,000 have comma? |
| `uppercase_ratio` | Ratio of uppercase letters in message |

### How Features Are Extracted

```python
extractor = BankAccountFeatureExtractor(bank_mapping=BANK_MAPPING)

# Single SMS
features = extractor.extract_features(
    text="Rs 500 debited from A/C XXXX1234. Avl Bal: Rs 10,000",
    sender="AD-HDFCBK-XX",
    clean_sender="HDFCBK"
)
# Returns dict with 25+ numeric values

# Batch (whole DataFrame)
df = extractor.extract_features_batch(df)
```

---

## Step 4 - ML Classification (Labeling Strategy)

**File:** `bank_account_classifier.py` | **Class:** `BankAccountClassifier`

### The Key Insight - Semi-Supervised Labeling

We do NOT have manually labeled training data. Instead we use **rule-based heuristics** to auto-generate labels, then train an ML model on those labels.

This is a semi-supervised / weakly-supervised approach common in NLP.

### Labeling Rules

**Label = 0 (False Positive / NOT a real bank account)**

```
1. Sender is CDSL or NSDL (demat accounts)
2. SMS contains demat keywords (demat, holdings, equity, etc.)
3. SMS is promotional (offer/cashback) AND has no transaction keyword
4. SMS is a service message (OTP/KYC) AND has no transaction keyword
5. SMS contains a URL AND no transaction keyword AND not a known bank
```

**Label = 1 (Real Bank Account)**

```
1. SMS has UTR number or UPI reference (almost always real)
2. SMS has debit/credit flag AND transaction keyword
3. SMS has merchant reference AND amount
4. SMS has timestamp AND amount AND balance keyword
5. Known bank sender with any bank-related signal
6. Multiple transaction indicators present together
```

```python
# Rule-based labels become Y (target variable)
y = classifier.create_rule_based_labels(df)

# Then we train ML on these labels
# ML learns the non-linear combinations of features that matter
classifier.train(df)
```

### Why Train ML on Rule-Based Labels?

| Approach | Pros | Cons |
|----------|------|------|
| Pure rules | Interpretable | Rigid, hard to maintain |
| Pure ML | Flexible, generalizes | Needs labeled data |
| Rules -> ML labels -> ML model | Best of both | Slightly circular |

The ML model generalizes beyond the rules - it finds patterns in feature combinations that the rules might miss.

---

## Step 5 - Model Training

**File:** `train_universal_model.py`

### Model: XGBoost Classifier

```python
XGBClassifier(
    n_estimators=200,    # 200 decision trees
    max_depth=8,         # Each tree up to 8 levels deep
    learning_rate=0.1,   # Shrinkage to prevent overfitting
    random_state=42,
    eval_metric='logloss'
)
```

Also supports: `RandomForestClassifier`, `LogisticRegression`

### Training Process

```python
# Step 1: Auto-label using rules
y = classifier.create_rule_based_labels(df_features)

# Step 2: Select feature columns (drop metadata)
feature_cols = [col for col in numeric_cols
                if col not in ['user_id', 'id', 'received_at', 'label']]

# Step 3: Train/test split
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)
# stratify=y ensures both splits have same class ratio

# Step 4: Train
model.fit(X_train, y_train)

# Step 5: Cross-validate
scores = cross_val_score(model, X, y, cv=5)
# 5-fold CV for robust accuracy estimate
```

### Multi-Source Training

The universal model is trained on data from 2 CSV files:
- `transactions.csv`
- `investmentdb_transactions_000000000000.csv`

Data is merged and deduplicated by `(user_id, received_at, body_text)` before training.

### Saved Model

```python
# Save
with open('models/universal_bank_classifier.pkl', 'wb') as f:
    pickle.dump({'model': self.model, 'feature_columns': self.feature_columns}, f)

# Load and predict on new data
classifier = BankAccountClassifier()
classifier.load_model('models/classifier_latest.pkl')
predictions = classifier.predict(new_df)
```

---

## Step 6 - Date and Amount Extraction

### Date Extraction

**File:** `enhanced_date_extraction.py` | **Class:** `DateExtractor`

Extracts transaction dates from SMS text. Supports multiple formats:

| Format | Example |
|--------|---------|
| DD-MM-YYYY | `12-01-2025` |
| DD/MM/YYYY | `10/02/2025` |
| DD-Mon-YYYY | `12-Jan-2025` |
| DD Mon | `15 Jan` (year inferred from message timestamp) |
| ISO | `2025-01-12` |
| Relative | `today`, `yesterday`, `y'day` |

```python
extractor = DateExtractor()
date = extractor.extract_date(
    text="Rs 500 debited on 12-Jan-25",
    reference_date=datetime(2025, 2, 11)
)
# Returns: datetime(2025, 1, 12)
```

**Smart year inference:** If a partial date like "15 Jan" would be in the future relative to the message timestamp, it assumes previous year automatically.

### Amount Extraction

**File:** `enhanced_amount_extraction.py`

```python
from enhanced_amount_extraction import extract_amount, clean_description

amount = extract_amount("Rs 1,00,000.00 debited from A/C")
# Returns: 100000.0

description = clean_description("Rs 500 debited from A/C XXXX1234. Avl Bal: Rs 9500")
# Returns cleaned merchant/description text
```

Handles: `Rs.`, `Rs`, `INR`, commas in Indian number format (1,00,000), decimal amounts.

---

## Model Performance

Latest model trained **Mar 2026** on 21,133 transactions across 12,040 users:

| Metric | Value |
|--------|-------|
| Test Accuracy | **99.95%** |
| Cross-Validation (5-fold) | **99.96% ± 0.04%** |
| Real Bank Accounts | 20,476 |
| False Positives Filtered | 657 |
| BANK_MAPPING senders | **150** |

Most users achieve 100% per-user accuracy. The 2 users at 0% accuracy had only 1 transaction each (edge cases).

### Retraining

Run full retrain whenever `BANK_MAPPING` is updated:

```bash
cd sms_parser
source ../bq_env/bin/activate
python3 train_universal_model.py
```

---

## Output

### From `bank_analyzer_hybrid.py` (single user analysis)

- `bank_account_specifications_hybrid.csv` - one row per unique account
- `bank_account_specifications_hybrid.xlsx` - same, formatted Excel

Columns include: `account_number`, `bank_name`, `account_type`, `balance`, `last_transaction_date`, `total_debits`, `total_credits`, `transaction_count`

### From `master_profile_builder.py` (all users)

- `master_financial_profiles.csv` - one row per user
- `master_financial_profiles.json` - detailed JSON per user

Each profile contains 6 sections:
1. **Bank accounts** - account, bank, balance, vintage, debit/credit stats
2. **Investments** - mutual fund folios, broker accounts, equity trading
3. **Loan insights** - lenders, EMIs, disbursals, failures
4. **Credit cards** - card, bank, spends, dues, payments
5. **Income/expense** - monthly credits vs debits, channel breakdown
6. **Sender summary** - count by DLT sender type (P/S/T/G) and category

---

## How to Explain This as a Data Science Project

### The Business Problem
"I built a system that reads raw bank SMS messages from Indian users and automatically extracts their financial information - which bank accounts they have, what transactions happened, and their overall financial health."

### The Data Science Challenge
"The challenge was that SMS data is very noisy. The same person gets OTPs, promotional messages, demat account alerts, and actual transaction alerts all mixed together. We needed to separate the signal from the noise."

### The Approach (Explain the pipeline)
"We built a 6-step pipeline:
1. **Filter** senders using India's DLT format to keep only bank messages
2. **Extract** account numbers using regex patterns (banks mask accounts like XXXX1234)
3. **Engineer 25+ features** from each SMS - things like 'does it have a balance keyword?', 'is the sender a known bank?', 'does it mention UTR number?'
4. **Label automatically** using business rules (heuristics) instead of manual labeling - this is called weakly supervised learning
5. **Train XGBoost** on those auto-labels - the model generalizes beyond the rigid rules
6. **Extract** dates, amounts, and transaction type from the classified messages"

### The ML Model Choice
"We used XGBoost because:
- It handles tabular/structured features well (our 25 binary/numeric features)
- It's interpretable - you can see feature importances
- It's fast to train and very accurate on structured data
- Ensemble of 200 trees handles edge cases well"

### The Results
"On 15,088 real SMS messages from 9,020 users, the model achieved 99.9% accuracy with 99.93% cross-validation score. It correctly identified 14,758 real bank accounts and filtered out 330 false positives (demat, OTP, promotional messages)."

### What Makes It Interesting (for interviews)
- **No manual labeling** - we used domain knowledge to write rules, then trained ML on those rules. This is called *weakly supervised* or *programmatic labeling* (similar to Snorkel framework)
- **Domain knowledge encoded** - the 100+ bank sender mapping, the DLT format filtering, the demat vs bank distinction - this domain knowledge is what makes the features meaningful
- **Multi-stage pipeline** - each stage reduces noise before passing to the next, which is better than trying to do everything with one model
- **Generalization** - trained on 9,020 users, works on any new Indian user's SMS dump
