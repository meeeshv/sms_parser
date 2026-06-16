"""
Bank Account Analyzer - HYBRID MODEL
Enhanced accuracy with Regex + ML Classifier
This script can be run directly or converted to notebook using: jupyter nbconvert --to notebook
"""

import pandas as pd
import json
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
import warnings
warnings.filterwarnings('ignore')

# Import hybrid model modules
# Import hybrid model modules
from enhanced_account_extraction import extract_account_number_enhanced, is_likely_crn_or_reference, is_likely_loan_account
from feature_engineering import BankAccountFeatureExtractor
from bank_account_classifier import BankAccountClassifier
from enhanced_date_extraction import DateExtractor
from enhanced_amount_extraction import extract_amount, clean_description

# ========== CONFIGURATION (CLI args override defaults) ==========
import argparse as _argparse
import os as _os

_parser = _argparse.ArgumentParser(description='SMS Bank Account Analyzer')
_parser.add_argument('--csv',     default=r'C:\Users\laban\Downloads\sqllab_untitled_query_2_20260603T073349.csv',
                     help='Path to input CSV file')
_parser.add_argument('--user_id', default='1749529697892314',
                     help='User ID to filter and process')
_args, _ = _parser.parse_known_args()

CSV_FILE_PATH = _args.csv
USER_ID       = _args.user_id

# ========== OUTPUT FOLDER PER USER ==========
OUTPUT_DIR = _os.path.join('outputs', str(USER_ID))
_os.makedirs(OUTPUT_DIR, exist_ok=True)

# Output files named after user_id
OUTPUT_CSV          = _os.path.join(OUTPUT_DIR, f'{USER_ID}_bank_account_specifications.csv')
TRANSACTION_LOG_PATH = _os.path.join(OUTPUT_DIR, f'{USER_ID}_transaction_log.csv')

# ML Classifier settings
USE_ML_CLASSIFIER = True
MODEL_TYPE = 'xgboost'

print('=' * 100)
print('🏦 BANK ACCOUNT ANALYZER - HYBRID MODEL')
print('=' * 100)
print(f'✅ Configuration loaded')
print(f'   Input: {CSV_FILE_PATH}')
print(f'   ML Classifier: {"Enabled" if USE_ML_CLASSIFIER else "Disabled"}')
print(f'   Model: {MODEL_TYPE}')
print()

# ========== BANK MAPPING ==========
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
    "CBIBNK": "Central Bank of India", "CNTBNK": "Central Bank of India", "CENBOI": "Central Bank of India",
    "CENTBK": "Central Bank of India",
    "IOBSMS": "Indian Overseas Bank", "IOBBKS": "Indian Overseas Bank",
    "IOBCHN": "Indian Overseas Bank",
    "BOMBNK": "Bank of Maharashtra", "MAHBNK": "Bank of Maharashtra", "MAHABK": "Bank of Maharashtra",
    "UCOBNK": "UCO Bank", "UCOSMS": "UCO Bank",
    "PSBBNK": "Punjab and Sind Bank", "PSBANX": "Punjab and Sind Bank",
    "PSBANK": "Punjab and Sind Bank",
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
    
    # === Regional Rural Banks (RRBs) ===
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

print(f'✅ Bank mapping loaded ({len(BANK_MAPPING)} senders)')

# ========== LOAD DATA ==========
print()
print('📂 Loading data...')
df = pd.read_csv(CSV_FILE_PATH)

if USER_ID:
    df = df[df['user_id'] == int(USER_ID)]
    
print(f'✅ Loaded {len(df)} messages')

# ========== AUTO-DETECT CSV FORMAT ==========
# New format: sender, message_body, timestamp columns directly available
# Old format: meta_info (JSON with sender), body_text, received_at columns

NEW_FORMAT_COLS = {'sender', 'message_body', 'timestamp'}
OLD_FORMAT_COLS = {'meta_info', 'body_text', 'received_at'}

if NEW_FORMAT_COLS.issubset(set(df.columns)):
    print('✅ Detected NEW CSV format (sender / message_body / timestamp)')
    # Map new column names to the names used throughout this script
    df['body_text'] = df['message_body']
    df['received_at'] = df['timestamp']
    # sender column already exists directly — no JSON extraction needed
elif OLD_FORMAT_COLS.issubset(set(df.columns)):
    print('✅ Detected OLD CSV format (meta_info / body_text / received_at)')
    # Extract sender from meta_info - use regex to handle double-escaped JSON from SQL exports
    import re as _re
    def extract_sender(meta_info):
        try:
            # First try normal JSON parse
            return json.loads(meta_info).get('sender', '')
        except Exception:
            pass
        try:
            # Fallback: regex extract "sender": "VALUE" directly from raw string
            m = _re.search(r'"sender"\s*:\s*"([^"]+)"', str(meta_info))
            return m.group(1) if m else ''
        except Exception:
            return ''
    df['sender'] = df['meta_info'].apply(extract_sender)
else:
    raise ValueError(
        f'❌ Unrecognised CSV format! Columns found: {list(df.columns)}\n'
        f'   Expected new format columns: {NEW_FORMAT_COLS}\n'
        f'   OR old format columns: {OLD_FORMAT_COLS}'
    )

print(f'✅ Extracted sender IDs')

# ========== STEP 1: Filter Sender IDs ==========
print()
print('🔍 Step 1: Filtering sender IDs...')
initial_count = len(df)

df = df[df['sender'].notna() & (df['sender'] != '')]
df = df[~df['sender'].str.match(r'^[+0-9]+$', na=False)]
df = df[df['sender'].str.match(r'^[A-Za-z0-9-]+$', na=False)]
df['hyphen_count'] = df['sender'].str.count('-')
# Accept standard DLT format XX-CODE-X (2 hyphens) AND legacy XX-CODE (1 hyphen)
# Legacy 1-hyphen senders like BV-SBIINB are real bank senders missing the DLT suffix
df = df[df['hyphen_count'] >= 1].copy()

print(f'   Removed {initial_count - len(df)} messages')
print(f'✅ Remaining: {len(df)} messages')

# ========== STEP 2: Extract Clean Sender ==========
print()
print('🔍 Step 2: Extracting clean sender names...')

def extract_clean_sender(sender):
    try:
        parts = sender.split('-')
        if len(parts) == 3:
            return parts[1]   # standard: AD-HDFCBK-S → HDFCBK
        if len(parts) == 2:
            return parts[1]   # legacy:   BV-SBIINB   → SBIINB
        return sender
    except:
        return sender

df['clean_sender'] = df['sender'].apply(extract_clean_sender)
print(f'✅ Extracted clean sender IDs')

# ========== STEP 3: Enhanced Account Extraction ==========
print()
print('💰 Step 3: Extracting account numbers with ENHANCED patterns...')

before = len(df)

# Use enhanced extraction
df['account_number'] = df['body_text'].apply(extract_account_number_enhanced)

# Fallback: known bank senders that don't include masked account numbers in SMS
# (e.g. Airtel Payments Bank says "a/c is credited" without XXXX format)
# Assign a synthetic account key so these transactions are not lost
_TXN_KEYWORDS = {'credited', 'debited', 'transaction', 'txn id', 'txn:', 'transfer', 'paid', 'received'}
_BANK_MAP_UPPER = {k.upper(): v for k, v in BANK_MAPPING.items()}

def _assign_fallback_account(row):
    if pd.notna(row['account_number']):
        return row['account_number']
    sender_key = str(row['clean_sender']).upper()
    if sender_key in _BANK_MAP_UPPER:
        msg_lower = str(row['body_text']).lower()
        if any(kw in msg_lower for kw in _TXN_KEYWORDS):
            return f'BANK_{sender_key}'
    return None

df['account_number'] = df.apply(_assign_fallback_account, axis=1)

# Filter out CRN/reference numbers
df['is_crn'] = df['body_text'].apply(is_likely_crn_or_reference)
df = df[~df['is_crn']].copy()

# Filter out LOAN accounts
df['is_loan'] = df['body_text'].apply(is_likely_loan_account)
df = df[~df['is_loan']].copy()

# Only keep messages with account numbers
df = df[df['account_number'].notna()].copy()

print(f'   Removed {before - len(df)} messages (no account, CRN, or loan account detected)')
print(f'✅ Found {len(df)} messages with account numbers')
print(f'   Unique accounts detected: {df["account_number"].nunique()}')

# ── Early exit if no bank messages found ─────────────────────────────────────
if len(df) == 0:
    print()
    print('⚠️  No bank account messages found for this user.')
    print('   This user may have no bank SMS or all were filtered as noise.')
    empty_cols = ['BANK ACCOUNT NUMBER', 'BANK NAME', 'LATEST BALANCE',
                  'AVG BALANCE OF LAST MONTH', 'AVG BALANCE OF LAST 3 MONTHS',
                  'RECENCY', 'VINTAGE', 'TOTAL TRANSACTIONS']
    pd.DataFrame(columns=empty_cols).to_csv(OUTPUT_CSV, index=False)
    pd.DataFrame(columns=empty_cols).to_excel(OUTPUT_EXCEL, index=False, engine='openpyxl')
    print(f'✅ Empty output saved to: {OUTPUT_DIR}/')
    print('All done! 🎉')
    import sys as _sys
    _sys.exit(0)

# ========== STEP 4: Feature Engineering ==========
if USE_ML_CLASSIFIER:
    print()
    print('🧠 Step 4: Extracting features for ML classification...')
    
    extractor = BankAccountFeatureExtractor(BANK_MAPPING)
    df = extractor.extract_features_batch(df)
    
    print(f'✅ Extracted {len([col for col in df.columns if col not in ["user_id", "id", "body_text", "sender", "meta_info"]])} features')
    
    # ========== STEP 5: ML Classification ==========
    print()
    print('🤖 Step 5: ML Classification...')
    
    import os
    classifier = BankAccountClassifier(model_type=MODEL_TYPE)
    
    # Try to load pre-trained universal model first
    UNIVERSAL_MODEL = 'models/universal_bank_classifier.pkl'
    
    metrics = None
    if os.path.exists(UNIVERSAL_MODEL):
        print(f'   📦 Loading pre-trained universal model: {UNIVERSAL_MODEL}')
        classifier.load_model(UNIVERSAL_MODEL)
        print(f'   ✅ Universal model loaded (trained on 13 users, 734K transactions)')
        print(f'      → Instant predictions, no training needed!')
    else:
        print(f'   ⚠️  Universal model not found: {UNIVERSAL_MODEL}')
        print(f'   🧠 Training new model on current data...')
        
        # Train on current data
        metrics = classifier.train(df)

        # Save trained model
        os.makedirs('models', exist_ok=True)
        classifier.save_model('models/classifier_latest.pkl')

        print(f'   ✅ Classifier trained')
        print(f'      Training samples: {metrics["total_samples"]}')
        print(f'      Real bank accounts: {metrics["positive_samples"]}')
        print(f'      False positives: {metrics["negative_samples"]}')
        print(f'      Test accuracy: {metrics["test_accuracy"]:.2%}')
        print(f'      CV score: {metrics["cv_mean"]:.2%} (+/- {metrics["cv_std"]:.2%})')
        print(f'      Model saved: models/classifier_latest.pkl')
    
    # Predict
    before_classification = len(df)
    df_before_filter = df.copy()  # Keep full data for validation report
    predictions = classifier.predict(df)
    df['is_real_bank'] = predictions
    df_before_filter['is_real_bank'] = predictions

    # --- Get confidence scores and export uncertain predictions for manual review ---
    probabilities = classifier.predict_proba(df)
    df['confidence'] = probabilities['prob_real_bank'].where(
        df['is_real_bank'] == 1,
        probabilities['prob_false_positive']
    )
    df_before_filter['confidence'] = df['confidence'].values
    df_before_filter['prob_real_bank'] = probabilities['prob_real_bank'].values

    UNCERTAINTY_THRESHOLD = 0.85
    uncertain = df[df['confidence'] < UNCERTAINTY_THRESHOLD].copy()

    CORRECTIONS_FILE = 'training_corrections.csv'

    if len(uncertain) > 0:
        uncertain_export = uncertain[['clean_sender', 'account_number', 'body_text',
                                      'is_real_bank', 'confidence', 'sender']].copy()
        uncertain_export = uncertain_export.sort_values('confidence')
        uncertain_export.insert(0, 'id', range(1, len(uncertain_export) + 1))
        uncertain_export['corrected_label'] = ''  # User fills this: 1=real, 0=false positive
        # [OUTPUT DISABLED] uncertain_export.to_csv(_os.path.join(OUTPUT_DIR, 'review_uncertain_predictions.csv'), index=False)
        print(f'\n   🔍 {len(uncertain)} UNCERTAIN predictions (confidence < {UNCERTAINTY_THRESHOLD:.0%})')
        print(f'      📋 review_uncertain_predictions (not saved — re-enable in code if needed)')
        print(f'      → Fill the "corrected_label" column (1=real bank, 0=false positive)')
        print(f'      → Then save as: {CORRECTIONS_FILE}')
    else:
        print(f'\n   ✅ All predictions are high confidence (>= {UNCERTAINTY_THRESHOLD:.0%})')

    # --- If corrections file exists from a previous run, retrain ---
    if os.path.exists(CORRECTIONS_FILE) and os.path.getsize(CORRECTIONS_FILE) > 10:
        corrections = pd.read_csv(CORRECTIONS_FILE)
        corrections = corrections[corrections['corrected_label'].notna() & (corrections['corrected_label'] != '')]
        if len(corrections) > 0:
            corrections = corrections.rename(columns={'corrected_label': 'label'})
            corrections['label'] = corrections['label'].astype(int)
            print(f'\n   🔄 Found {len(corrections)} manual corrections in {CORRECTIONS_FILE}')
            retrain_metrics = classifier.retrain_with_corrections(df, corrections, save_path=UNIVERSAL_MODEL)
            if retrain_metrics.get('test_accuracy') is not None:
                print(f'      Retrained accuracy: {retrain_metrics["test_accuracy"]:.2%}')
                print(f'      CV score: {retrain_metrics["cv_mean"]:.2%} (+/- {retrain_metrics["cv_std"]:.2%})')
                print(f'      ✅ Universal model updated: {UNIVERSAL_MODEL}')
            else:
                print(f'      ⚠️  Retraining skipped (see reason above). Model unchanged.')

            # Re-predict with retrained model (only if model was actually updated)
            if retrain_metrics.get('test_accuracy') is not None:
                predictions = classifier.predict(df)
                df['is_real_bank'] = predictions
                df_before_filter['is_real_bank'] = predictions
                print(f'      ✅ Predictions updated with retrained model')


    # Show filtered accounts
    false_positives = df[df['is_real_bank'] == 0].copy()
    if len(false_positives) > 0:
        print()
        print(f'⚠️  Identified {len(false_positives)} FALSE POSITIVES (filtered out):')

        # Assign reason for each false positive
        def get_filter_reason(row):
            if row.get('is_cdsl_sender', 0) == 1:
                return 'CDSL Demat Account'
            elif row.get('is_nsdl_sender', 0) == 1:
                return 'NSDL Demat Account'
            elif row.get('has_demat_keyword', 0) == 1:
                return 'Demat Keyword Detected'
            elif row.get('has_promotional_keyword', 0) == 1:
                return 'Promotional Message'
            elif row.get('has_service_keyword', 0) == 1:
                return 'Service Message (OTP/KYC)'
            elif row.get('sender_in_bank_mapping', 0) == 0:
                return 'Sender Not in Bank Mapping'
            else:
                return 'Low confidence bank transaction'

        false_positives['filter_reason'] = false_positives.apply(get_filter_reason, axis=1)
        false_positives['in_bank_mapping'] = false_positives['clean_sender'].map(
            lambda s: 'Yes' if s in BANK_MAPPING else 'No'
        )

        for _, row in false_positives.head(10).iterrows():
            print(f'   - Account {row["account_number"]} from {row["clean_sender"]}')
            print(f'     Reason: {row["filter_reason"]}')

        # --- Save false positives for review ---
        review_cols = ['clean_sender', 'account_number', 'filter_reason',
                       'in_bank_mapping', 'body_text', 'sender']
        review_cols = [c for c in review_cols if c in false_positives.columns]
        # [OUTPUT DISABLED] false_positives[review_cols].to_csv(_os.path.join(OUTPUT_DIR, 'review_false_positives.csv'), index=False)
        print(f'\n   📋 {len(false_positives)} false positives identified (file save disabled — re-enable in code if needed)')
        print('      → Review this file and mark rows that are actually real banks')

        # --- Find unknown senders that might be real banks ---
        unknown_senders = false_positives[
            (false_positives['in_bank_mapping'] == 'No') &
            (false_positives['filter_reason'] == 'Sender Not in Bank Mapping')
        ]['clean_sender'].value_counts()

        if len(unknown_senders) > 0:
            print(f'\n   🔍 {len(unknown_senders)} UNKNOWN senders filtered out (may be real banks):')
            for sender, count in unknown_senders.items():
                print(f'      {sender} ({count} messages)')
            # [OUTPUT DISABLED] unknown_senders.reset_index().rename(
            #     columns={'clean_sender': 'sender_code', 'count': 'message_count'}
            # ).to_csv(_os.path.join(OUTPUT_DIR, 'review_unknown_senders.csv'), index=False)
            print(f'      📋 Unknown senders listed above (file save disabled — re-enable in code if needed)')
            print(f'      → Add real banks to BANK_MAPPING in bank_analyzer_hybrid.py (line 43)')

    # Filter to only real bank accounts
    df = df[df['is_real_bank'] == 1].copy()

    print()
    print(f'✅ Filtered to {len(df)} REAL bank account transactions')
    print(f'   Removed {before_classification - len(df)} false positives')

# ========== STEP 6: Extract Balance ==========
print()
print('💵 Step 6: Extracting balance information...')

def extract_balance(text):
    import re
    text = str(text).lower()
    patterns = [
        # Pattern 1: "A/c Bal is INR AMOUNT" or "AVL Bal is INR AMOUNT" (Bank of Maharashtra format)
        r'(?:a/c|avl|available)\s+bal\s+is\s+(?:rs\.?|inr)\s*([0-9,]+\.?\d*)',
        # Pattern 2: "Balance as of DATE Rs.AMOUNT"
        r'balance\s+as\s+of\s+[a-z0-9-]+\s+rs\.?\s*([0-9,]*\.?[0-9]+)',
        # Pattern 3: "balance is Rs.AMOUNT" (with words in between)
        r'balance\s+(?:is|:)?\s*(?:rs\.?|inr)\s*([0-9,]+\.?\d*)',
        # Pattern 4: Broad match for "Balance:", "Bal:", "Avl. Bal.", etc.
        # Updated to handle optional dots (e.g. "Avl. Bal.")
        r'(?:bal|balance|avl\.?\s*bal\.?|available\.?\s*bal\.?)[:\s]*(?:rs\.?|inr)?\s*([0-9,]+\.?\d*)',
        # Pattern 5: "Rs.AMOUNT balance"
        r'(?:rs\.?|inr)\s*([0-9,]+\.?\d*)\s*(?:bal|balance)',
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            try:
                # Clean up the amount string (remove commas, handle multiple dots)
                amount_str = match.group(1).replace(',', '')
                # Handle cases like "..03" -> "0.03"
                amount_str = re.sub(r'^\.+', '0.', amount_str)
                return float(amount_str)
            except:
                pass
    return None

df['balance'] = df['body_text'].apply(extract_balance)
df['bank_name'] = df['clean_sender'].map(BANK_MAPPING)
# Handle varying datetime formats in the data
try:
    df['received_at'] = pd.to_datetime(df['received_at'], format='mixed', utc=True)
except:
    df['received_at'] = pd.to_datetime(df['received_at'], utc=True, errors='coerce')

print(f'✅ Balance extracted')
print(f'   Messages with balance: {df["balance"].notna().sum()}')

# ========== STEP 6b: Enhanced Details Extraction ==========
print()
print('📅 Step 6b: Extracting enhanced details (Date, Amount, Description)...')

date_extractor = DateExtractor()

# Extract Date (pass received_at as reference)
df['transaction_date'] = df.apply(lambda row: date_extractor.extract_date(row['body_text'], row['received_at']), axis=1)

# Fallback to received_at if no date found
# Use received_at (already datetime with timezone) - convert to date or keep datetime?
# extract_date returns datetime. received_at is datetime (utc=True).
# Let's align timezones or just keep as is?
# extract_date returns naive datetime usually (from manual construction). 
# It's safer to make received_at naive or make extracted aware.
# For simplicity, we'll strip timezone from received_at for the fallback to match naive extracted.
df['transaction_date'] = df['transaction_date'].fillna(df['received_at'].dt.tz_localize(None))

# Extract Amount (Standardized)
df['transaction_amount'] = df['body_text'].apply(extract_amount)

# Extract Clean Description
df['description'] = df['body_text'].apply(clean_description)

print(f'✅ Details extracted')


# ========== STEP 7: Remove Duplicates ==========
print()
print('🗑️  Step 7: Removing duplicate transactions...')

before = len(df)
df = df.sort_values('received_at')
df['time_group'] = df['received_at'].dt.floor('1min')
df = df.drop_duplicates(subset=['account_number', 'balance', 'time_group'], keep='first')
df = df.drop(columns=['time_group'])

print(f'   Removed {before - len(df)} duplicates')
print(f'✅ Remaining: {len(df)} unique transactions')

# ========== STEP 8: Calculate Account Specifications ==========
print()
print('📊 Step 8: Calculating account specifications...')

account_stats = []

for account, group in df.groupby('account_number'):
    # Determine primary bank
    bank_counts = group[group['bank_name'].notna()]['bank_name'].value_counts()
    
    if len(bank_counts) > 0:
        bank = bank_counts.index[0]
    else:
        bank = group['clean_sender'].value_counts().index[0]
    
    # Get balances
    balances = group[group['balance'].notna()].sort_values('received_at')
    latest_balance = balances['balance'].iloc[-1] if len(balances) > 0 else None
    
    # Average balances
    now = pd.Timestamp.now(tz='UTC')
    one_month_ago = now - pd.Timedelta(days=30)
    three_months_ago = now - pd.Timedelta(days=90)
    
    avg_1m = balances[balances['received_at'] >= one_month_ago]['balance'].mean()
    avg_3m = balances[balances['received_at'] >= three_months_ago]['balance'].mean()
    
    # Recency & Vintage
    recency = (now - group['received_at'].max()).days
    vintage = (now - group['received_at'].min()).days
    
    account_stats.append({
        'BANK ACCOUNT NUMBER': account,
        'BANK NAME': bank,
        'LATEST BALANCE': latest_balance,
        'AVG BALANCE OF LAST MONTH': avg_1m,
        'AVG BALANCE OF LAST 3 MONTHS': avg_3m,
        'RECENCY': recency,
        'VINTAGE': vintage,
        'TOTAL TRANSACTIONS': len(group)
    })

account_df = pd.DataFrame(account_stats)
if len(account_df) > 0:
    account_df = account_df.sort_values('TOTAL TRANSACTIONS', ascending=False)

print(f'✅ Found {len(account_df)} unique bank accounts')

# ========== DISPLAY REPORT ==========
print()
print('=' * 110)
print('BANK ACCOUNT SPECIFICATIONS - HYBRID MODEL')
print('=' * 110)
print(f'Number of Bank Accounts: {len(account_df)}')
print()

if len(account_df) > 0:
    print(f"{' ACCOUNT':<20} {'BANK':<25} {'LATEST':<15} {'AVG(1M)':<15} {'AVG(3M)':<15} {'REC':<6} {'VIN':<6}")
    print(f"{'NUMBER':<20} {'NAME':<25} {'BALANCE':<15} {'BALANCE':<15} {'BALANCE':<15} {'DAYS':<6} {'DAYS':<6}")
    print('-' * 110)
    
    for _, row in account_df.iterrows():
        latest = f"Rs {row['LATEST BALANCE']:,.0f}" if pd.notna(row['LATEST BALANCE']) else ""
        avg1 = f"Rs {row['AVG BALANCE OF LAST MONTH']:,.0f}" if pd.notna(row['AVG BALANCE OF LAST MONTH']) else ""
        avg3 = f"Rs {row['AVG BALANCE OF LAST 3 MONTHS']:,.0f}" if pd.notna(row['AVG BALANCE OF LAST 3 MONTHS']) else ""
        
        print(f"{row['BANK ACCOUNT NUMBER']:<20} {row['BANK NAME']:<25} {latest:<15} {avg1:<15} {avg3:<15} {row['RECENCY']:<6} {row['VINTAGE']:<6}")
    
    print('=' * 110)
else:
    print('No bank accounts found')
    print('=' * 110)

# ========== SAVE OUTPUTS ==========
if len(account_df) > 0:
    print()
    print('💾 Saving outputs...')

    # Save bank account specifications CSV (named after user_id)
    account_df.to_csv(OUTPUT_CSV, index=False)
    print(f'✅ Bank Accounts CSV saved: {OUTPUT_CSV}')

    # [EXCEL DISABLED] account_df.to_excel(...) — re-enable if needed

    # Save transaction log CSV (named after user_id)
    df_sorted = df.copy()
    try:
        df_sorted = df_sorted.sort_values('transaction_date', ascending=False, na_position='last')
    except (TypeError, ValueError):
        df_sorted['_sort_key'] = df_sorted['transaction_date'].astype(str)
        df_sorted = df_sorted.sort_values('_sort_key', ascending=False, na_position='last')
        df_sorted = df_sorted.drop('_sort_key', axis=1)

    log_cols = ['transaction_date', 'account_number', 'bank_name', 'transaction_amount',
                'description', 'balance', 'body_text', 'sender']
    log_cols = [c for c in log_cols if c in df_sorted.columns]
    df_sorted[log_cols].to_csv(TRANSACTION_LOG_PATH, index=False)
    print(f'✅ Transaction Log CSV saved: {TRANSACTION_LOG_PATH}')

# ========== SUMMARY ==========
print()
print('=' * 80)
print('✅ COMPLETE!')
print('=' * 80)
print()
print('Summary:')
print(f'   Total Transactions: {len(df)}')
print(f'   Bank Accounts: {len(account_df)}')
print()
if USE_ML_CLASSIFIER:
    print('Hybrid Model Performance:')
    print(f'   Model Type: {MODEL_TYPE}')
    if 'metrics' in dir() and metrics:
        print(f'   Accuracy: {metrics["test_accuracy"]:.2%}')
    else:
        print(f'   Model: Pre-trained (universal)')
    print(f'   False Positives Filtered: {before_classification - len(df)}')
    print()
    
print('Files Generated:')
print(f'   1. {OUTPUT_CSV}')
print(f'   2. {TRANSACTION_LOG_PATH}')

# ========== VALIDATION REPORT ==========
if USE_ML_CLASSIFIER:
    print()
    print('=' * 110)
    print('VALIDATION REPORT - Are we finding ALL bank accounts?')
    print('=' * 110)

    kept = df_before_filter[df_before_filter['is_real_bank'] == 1]
    removed = df_before_filter[df_before_filter['is_real_bank'] == 0]

    # 1. Pipeline funnel
    print()
    print('1. PIPELINE FUNNEL')
    print(f'   Total SMS loaded:              {initial_count}')
    print(f'   After sender filter:           {initial_count - (initial_count - before_classification) + before_classification}')
    print(f'   With account numbers:          {before_classification}')
    print(f'   Classified as REAL bank:       {len(kept)}')
    print(f'   Classified as FALSE POSITIVE:  {len(removed)}')
    print(f'   After dedup:                   {len(df)}')
    print(f'   Final bank accounts:           {len(account_df)}')

    # 2. Per-account coverage
    print()
    print('2. ACCOUNT COVERAGE (All accounts found in SMS)')
    print(f'   {"ACCOUNT":<18} {"SENDER":<12} {"IN MAPPING":<12} {"KEPT":<6} {"REMOVED":<8} {"STATUS":<20}')
    print(f'   {"-"*18} {"-"*12} {"-"*12} {"-"*6} {"-"*8} {"-"*20}')

    all_accounts = df_before_filter.groupby('account_number')
    missed_accounts = []

    for acc, grp in all_accounts:
        sender = grp['clean_sender'].mode().iloc[0] if len(grp) > 0 else '?'
        in_mapping = 'Yes' if sender in BANK_MAPPING else 'No'
        kept_count = int((grp['is_real_bank'] == 1).sum())
        removed_count = int((grp['is_real_bank'] == 0).sum())

        if kept_count > 0:
            status = 'FOUND'
        elif removed_count > 0 and in_mapping == 'Yes':
            status = 'MISSED (KNOWN BANK!)'
            missed_accounts.append((acc, sender))
        else:
            status = 'FILTERED OUT'

        print(f'   {acc:<18} {sender:<12} {in_mapping:<12} {kept_count:<6} {removed_count:<8} {status}')

    # 3. Missed accounts alert
    if missed_accounts:
        print()
        print(f'   *** WARNING: {len(missed_accounts)} accounts from KNOWN BANKS were completely filtered out! ***')
        for acc, sender in missed_accounts:
            sample_msg = df_before_filter[df_before_filter['account_number'] == acc]['body_text'].iloc[0][:80]
            print(f'       {acc} ({BANK_MAPPING.get(sender, sender)}): "{sample_msg}..."')
        print(f'   → These need investigation — the model may be wrong on these')
    else:
        print()
        print('   *** No known bank accounts were missed ***')

    # 4. False positive breakdown
    print()
    print('3. FALSE POSITIVE BREAKDOWN')
    if len(removed) > 0:
        reasons = removed.apply(get_filter_reason, axis=1).value_counts()
        for reason, count in reasons.items():
            print(f'   {reason:<35} {count:>4} messages')

        # Check if any removed messages have high prob_real_bank (model unsure)
        borderline = removed[removed['prob_real_bank'] > 0.3]
        if len(borderline) > 0:
            print()
            print(f'   *** {len(borderline)} removed messages had >30% real-bank probability (borderline): ***')
            for _, row in borderline.sort_values('prob_real_bank', ascending=False).head(5).iterrows():
                print(f'       {row["account_number"]} ({row["clean_sender"]}) prob={row["prob_real_bank"]:.0%}: "{row["body_text"][:70]}..."')
    else:
        print('   No false positives — all messages classified as real bank')

    # 5. Per-bank summary
    print()
    print('4. PER-BANK DETECTION SUMMARY')
    bank_stats = kept.groupby('clean_sender').agg(
        messages=('is_real_bank', 'count'),
        accounts=('account_number', 'nunique')
    ).sort_values('messages', ascending=False)

    print(f'   {"SENDER":<12} {"BANK NAME":<30} {"MESSAGES":<10} {"ACCOUNTS":<10}')
    print(f'   {"-"*12} {"-"*30} {"-"*10} {"-"*10}')
    for sender, row in bank_stats.iterrows():
        bank_name = BANK_MAPPING.get(sender, '(UNKNOWN)')
        print(f'   {sender:<12} {bank_name:<30} {row["messages"]:<10} {row["accounts"]:<10}')

    # Save validation report
    validation_data = []
    for acc, grp in all_accounts:
        sender = grp['clean_sender'].mode().iloc[0]
        kept_count = int((grp['is_real_bank'] == 1).sum())
        removed_count = int((grp['is_real_bank'] == 0).sum())
        avg_confidence = grp['confidence'].mean()
        validation_data.append({
            'account_number': acc,
            'sender': sender,
            'bank_name': BANK_MAPPING.get(sender, ''),
            'in_mapping': sender in BANK_MAPPING,
            'messages_kept': kept_count,
            'messages_removed': removed_count,
            'avg_confidence': round(avg_confidence, 3),
            'status': 'FOUND' if kept_count > 0 else ('MISSED' if sender in BANK_MAPPING else 'FILTERED')
        })

    # [OUTPUT DISABLED] validation report — logic runs above, file save disabled
    # pd.DataFrame(validation_data).to_csv(_os.path.join(OUTPUT_DIR, 'validation_report.csv'), index=False)
    print()
    print(f'   📋 Validation report generated (file save disabled — re-enable in code if needed)')

    print()
    print('=' * 110)

print()
print('All done! 🎉')
