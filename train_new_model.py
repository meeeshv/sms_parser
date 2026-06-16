"""
Train Universal Model on New Dataset Only
Trains a fresh model on the new user data without combining with old data
"""

import pandas as pd
import os
import pickle
from datetime import datetime

# Import modules
from enhanced_account_extraction import extract_account_number_enhanced, is_likely_crn_or_reference, is_likely_loan_account
from feature_engineering import BankAccountFeatureExtractor
from bank_account_classifier import BankAccountClassifier
from bank_analyzer_hybrid import BANK_MAPPING

# Configuration
UNIVERSAL_MODEL = 'models/universal_bank_classifier.pkl'
TRAINING_HISTORY = 'models/training_history.pkl'

# Best hyperparameters
BEST_HYPERPARAMETERS = {
    'n_estimators': 200,
    'max_depth': 8,
    'learning_rate': 0.1,
    'subsample': 0.8,
    'colsample_bytree': 0.8,
    'min_child_weight': 1,
    'gamma': 0,
    'reg_alpha': 0,
    'reg_lambda': 1,
}

def extract_clean_sender(sender_raw):
    """Extract clean sender ID"""
    if not sender_raw or pd.isna(sender_raw):
        return None
    sender_str = str(sender_raw).upper()
    if sender_str.startswith('+') or sender_str.replace('-', '').replace(' ', '').isdigit():
        return None
    if '-' in sender_str:
        parts = sender_str.split('-')
        if len(parts) >= 2:
            return parts[1] if len(parts) == 3 else parts[0]
    return sender_str

def train_on_new_data(csv_path):
    """
    Train a fresh universal model on new data only
    
    Args:
        csv_path: Path to the CSV file with new user data
    """
    print("=" * 80)
    print("TRAINING UNIVERSAL MODEL ON NEW DATA")
    print("=" * 80)
    print()
    
    # Step 1: Load new dataset
    print("📂 Step 1: Loading new user data...")
    df = pd.read_csv(csv_path)
    # Normalize column names: new BQ schema uses message_body / timestamp
    if 'message_body' in df.columns and 'body_text' not in df.columns:
        df.rename(columns={'message_body': 'body_text'}, inplace=True)
    if 'timestamp' in df.columns and 'received_at' not in df.columns:
        df.rename(columns={'timestamp': 'received_at'}, inplace=True)
    print(f"   Dataset: {len(df):,} transactions from {df['user_id'].nunique():,} users")
    print()

    # Step 2: Use sender column directly (no JSON parsing needed)
    print("🔍 Step 2: Processing sender column...")
    df['sender'] = df['sender'].fillna('')
    df['clean_sender'] = df['sender'].apply(extract_clean_sender)
    print("   ✅ Processed senders")
    print()
    
    # Extract accounts
    print("💰 Step 3: Extracting accounts...")
    before = len(df)
    df['account_number'] = df['body_text'].apply(extract_account_number_enhanced)
    df['is_crn'] = df['body_text'].apply(is_likely_crn_or_reference)
    df = df[~df['is_crn']].copy()
    df['is_loan'] = df['body_text'].apply(is_likely_loan_account)
    df = df[~df['is_loan']].copy()
    df = df[df['account_number'].notna()].copy()
    
    print(f"   Removed {before - len(df):,} messages (no account/CRN/loan)")
    print(f"   ✅ Found {len(df):,} messages with accounts")
    print()
    
    # Feature engineering
    print("🧠 Step 4: Extracting features...")
    extractor = BankAccountFeatureExtractor(BANK_MAPPING)
    df = extractor.extract_features_batch(df)
    print("   ✅ Extracted features")
    print()
    
    # Train classifier with best hyperparameters
    print("🤖 Step 5: Training universal model...")
    print(f"   Using optimized hyperparameters: {BEST_HYPERPARAMETERS}")
    
    classifier = BankAccountClassifier(model_type='xgboost')
    
    # Override default hyperparameters with tuned values
    from xgboost import XGBClassifier
    classifier.model = XGBClassifier(
        **BEST_HYPERPARAMETERS,
        random_state=42,
        eval_metric='logloss',
        tree_method='hist',
        n_jobs=-1
    )
    
    metrics = classifier.train(df)
    
    print(f"   ✅ Training complete")
    print(f"      Total samples: {metrics['total_samples']:,}")
    print(f"      Real bank accounts: {metrics['positive_samples']:,}")
    print(f"      False positives: {metrics['negative_samples']:,}")
    print(f"      Test accuracy: {metrics['test_accuracy']:.2%}")
    print(f"      CV score: {metrics['cv_mean']:.2%} (+/- {metrics['cv_std']:.2%})")
    print()
    
    # Save model
    print("💾 Step 6: Saving universal model...")
    os.makedirs(os.path.dirname(UNIVERSAL_MODEL), exist_ok=True)
    classifier.save_model(UNIVERSAL_MODEL)
    print(f"   ✅ Model saved: {UNIVERSAL_MODEL}")
    print()
    
    # Save training history
    print("📝 Step 7: Saving training history...")
    history = {
        'trained_users': df['user_id'].unique().tolist(),
        'training_dates': [datetime.now().strftime('%Y-%m-%d %H:%M:%S')],
        'accuracies': [metrics['test_accuracy']],
        'total_transactions': [len(df)],
        'dataset': csv_path
    }
    with open(TRAINING_HISTORY, 'wb') as f:
        pickle.dump(history, f)
    print(f"   ✅ History saved: {TRAINING_HISTORY}")
    print()
    
    print("=" * 80)
    print("✅ TRAINING COMPLETE!")
    print("=" * 80)
    print()
    print(f"Universal model trained on {len(history['trained_users']):,} users")
    print(f"Total transactions: {metrics['total_samples']:,}")
    print(f"Model accuracy: {metrics['test_accuracy']:.2%}")
    print()
    
    return metrics

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python3 train_new_model.py <path_to_csv>")
        sys.exit(1)
    
    csv_path = sys.argv[1]
    
    if not os.path.exists(csv_path):
        print(f"Error: File not found: {csv_path}")
        sys.exit(1)
    
    print(f"Training new model on: {csv_path}\n")
    train_on_new_data(csv_path)
