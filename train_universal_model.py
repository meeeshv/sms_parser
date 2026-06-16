"""
Universal Bank Account Model Trainer
Trains on data from 13 users to build a robust, production-ready classifier
"""

import pandas as pd
import os
from datetime import datetime

# Import modules
from enhanced_account_extraction import extract_account_number_enhanced, is_likely_crn_or_reference, is_likely_loan_account
from feature_engineering import BankAccountFeatureExtractor
from bank_account_classifier import BankAccountClassifier
from enhanced_date_extraction import DateExtractor
from enhanced_amount_extraction import extract_amount, clean_description

# Load bank mapping from bank_analyzer_hybrid  
from bank_analyzer_hybrid import BANK_MAPPING

# Configuration
TRANSACTIONS_FILES = [
    '/Users/macbookpro2/Downloads/transactions.csv',
    '/Users/macbookpro2/Downloads/investmentdb_transactions_000000000000.csv',
]
OUTPUT_MODEL = 'models/universal_bank_classifier.pkl'
OUTPUT_REPORT = 'universal_model_report.txt'

def extract_clean_sender(sender_raw):
    """Extract clean sender ID"""
    if not sender_raw or pd.isna(sender_raw):
        return None
    
    sender_str = str(sender_raw).upper()
    
    # Skip phone numbers
    if sender_str.startswith('+') or sender_str.replace('-', '').replace(' ', '').isdigit():
        return None
    
    # Format: XX-SENDER-YY (3 parts) or XX-SENDER (2 parts, legacy)
    if '-' in sender_str:
        parts = sender_str.split('-')
        if len(parts) == 3:
            return parts[1]   # AD-HDFCBK-S → HDFCBK
        if len(parts) == 2:
            return parts[1]   # BV-SBIINB   → SBIINB
    
    return sender_str

print("=" * 80)
print("UNIVERSAL BANK ACCOUNT MODEL TRAINER")
print("=" * 80)
print()

# Step 1: Load data from all sources
print("📂 Step 1: Loading multi-user dataset...")
dfs = []
for f in TRANSACTIONS_FILES:
    if os.path.exists(f):
        chunk = pd.read_csv(f)
        # Normalize column names: new BQ schema uses message_body / timestamp
        if 'message_body' in chunk.columns and 'body_text' not in chunk.columns:
            chunk.rename(columns={'message_body': 'body_text'}, inplace=True)
        if 'timestamp' in chunk.columns and 'received_at' not in chunk.columns:
            chunk.rename(columns={'timestamp': 'received_at'}, inplace=True)
        print(f"   Loaded {len(chunk):,} rows from {os.path.basename(f)}")
        dfs.append(chunk)
    else:
        print(f"   ⚠️  File not found: {f}")
df = pd.concat(dfs, ignore_index=True).drop_duplicates(subset=['user_id', 'received_at', 'body_text'])
print(f"   Total rows (deduplicated): {len(df):,}")
print(f"   Unique users: {df['user_id'].nunique()}")
print()

# Step 2: Extract sender from meta_info JSON (or use sender column if present)
print("🔍 Step 2: Extracting sender from meta_info...")
import json as _json

def _get_sender(row):
    # If direct sender column exists and is populated, use it
    if 'sender' in row and pd.notna(row.get('sender')) and str(row.get('sender', '')).strip():
        return str(row['sender']).strip()
    # Otherwise parse from meta_info JSON
    try:
        return _json.loads(row['meta_info']).get('sender', '')
    except Exception:
        return ''

df['sender'] = df.apply(_get_sender, axis=1)
df['clean_sender'] = df['sender'].apply(extract_clean_sender)
print(f"✅ Processed {df['clean_sender'].nunique()} unique sender IDs")
print()

# Step 3: Extract account numbers
print("💰 Step 3: Extracting account numbers...")
before = len(df)

# Apply extraction
df['account_number'] = df['body_text'].apply(extract_account_number_enhanced)

# Filter CRNs and loans
df['is_crn'] = df['body_text'].apply(is_likely_crn_or_reference)
df = df[~df['is_crn']].copy()

df['is_loan'] = df['body_text'].apply(is_likely_loan_account)
df = df[~df['is_loan']].copy()

# Only keep msgs with account numbers
df = df[df['account_number'].notna()].copy()

print(f"   Removed {before - len(df):,} messages (no account/CRN/loan)")
print(f"✅ Found {len(df):,} messages with accounts")
print(f"   Unique accounts: {df['account_number'].nunique():,}")
print()

# Step 4: Feature engineering
print("🧠 Step 4: Extracting features...")
extractor = BankAccountFeatureExtractor(BANK_MAPPING)
df = extractor.extract_features_batch(df)
print(f"✅ Extracted features")
print()

# Step 5: Train classifier
print("🤖 Step 5: Training universal XGBoost classifier...")
classifier = BankAccountClassifier(model_type='xgboost')
metrics = classifier.train(df)

print(f"✅ Training complete")
print(f"   Total samples: {metrics['total_samples']:,}")
print(f"   Real bank accounts: {metrics['positive_samples']:,}")
print(f"   False positives: {metrics['negative_samples']:,}")
print(f"   Test accuracy: {metrics['test_accuracy']:.2%}")
print(f"   CV score: {metrics['cv_mean']:.2%} (+/- {metrics['cv_std']:.2%})")
print()

# Step 6: Save model
print("💾 Step 6: Saving model...")
os.makedirs(os.path.dirname(OUTPUT_MODEL), exist_ok=True)
classifier.save_model(OUTPUT_MODEL)
print(f"✅ Model saved: {OUTPUT_MODEL}")
print()

# Step 7: Per-user validation
print("📊 Step 7: Cross-user validation...")
user_results = []

predictions = classifier.predict(df)
df['predicted_real_bank'] = predictions

for user_id in df['user_id'].unique():
    user_df = df[df['user_id'] == user_id]
    user_labels = classifier.create_rule_based_labels(user_df)
    user_preds = classifier.predict(user_df)
    
    accuracy = (user_labels == user_preds).mean()
    
    user_results.append({
        'user_id': user_id,
        'transactions': len(user_df),
        'accounts': user_df['account_number'].nunique(),
        'accuracy': accuracy
    })

results_df = pd.DataFrame(user_results).sort_values('accuracy')
print("\nPer-User Results:")
print(results_df.to_string(index=False))
print()

# Step 8: Coverage analysis
print("📈 Step 8: Bank coverage analysis...")
total_senders = df['clean_sender'].nunique()
mapped_senders = df[df['clean_sender'].isin(BANK_MAPPING.keys())]['clean_sender'].nunique()
coverage = mapped_senders / total_senders if total_senders > 0 else 0

print(f"   Total unique senders: {total_senders}")
print(f"   Mapped in BANK_MAPPING: {mapped_senders}")
print(f"   Coverage: {coverage:.1%}")
print()

# Step 9: Generate report
print("📝 Step 9: Generating report...")
with open(OUTPUT_REPORT, 'w') as f:
    f.write("UNIVERSAL BANK ACCOUNT MODEL - TRAINING REPORT\n")
    f.write("=" * 80 + "\n\n")
    f.write(f"Training Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    f.write(f"Datasets: {', '.join(os.path.basename(f) for f in TRANSACTIONS_FILES)}\n")
    f.write(f"Total Transactions: {metrics['total_samples']:,}\n")
    f.write(f"Unique Users: {df['user_id'].nunique()}\n")
    f.write(f"Unique Accounts: {df['account_number'].nunique()}\n\n")
    
    f.write("MODEL PERFORMANCE\n")
    f.write("-" * 80 + "\n")
    f.write(f"Test Accuracy: {metrics['test_accuracy']:.2%}\n")
    f.write(f"Cross-Validation: {metrics['cv_mean']:.2%} (+/- {metrics['cv_std']:.2%})\n")
    f.write(f"Real Bank Accounts: {metrics['positive_samples']:,}\n")
    f.write(f"False Positives Filtered: {metrics['negative_samples']:,}\n\n")
    
    f.write("PER-USER VALIDATION\n")
    f.write("-" * 80 + "\n")
    f.write(results_df.to_string(index=False))
    f.write("\n\n")
    
    f.write("BANK MAPPING COVERAGE\n")
    f.write("-" * 80 + "\n")
    f.write(f"Total Unique Senders: {total_senders}\n")
    f.write(f"Mapped Senders: {mapped_senders}\n")
    f.write(f"Coverage: {coverage:.1%}\n")
    f.write(f"Total Banks in Mapping: {len(BANK_MAPPING)}\n\n")

    if 'feature_importance' in metrics:
        f.write("TOP FEATURE IMPORTANCES\n")
        f.write("-" * 80 + "\n")
        f.write(metrics['feature_importance'].head(20).to_string(index=False))
        f.write("\n")

print(f"✅ Report saved: {OUTPUT_REPORT}")
print()

print("=" * 80)
print("✅ UNIVERSAL MODEL TRAINING COMPLETE!")
print("=" * 80)
print()
print(f"Model: {OUTPUT_MODEL}")
print(f"Report: {OUTPUT_REPORT}")
print()
print("Next steps:")
print("1. Review per-user validation results")
print("2. Update bank_analyzer_hybrid.py to use this universal model")
print("3. Test on new users")
