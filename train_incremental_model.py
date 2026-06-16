"""
Incremental Universal Model Training
Continuously improves the universal model by adding new users to the training set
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
TRANSACTIONS_CSV = '/Users/macbookpro2/Downloads/transactions.csv'

# Best hyperparameters (will be updated after tuning)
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

def load_training_history():
    """Load history of which users have been trained on"""
    if os.path.exists(TRAINING_HISTORY):
        with open(TRAINING_HISTORY, 'rb') as f:
            return pickle.load(f)
    return {
        'trained_users': [],
        'training_dates': [],
        'accuracies': [],
        'total_transactions': [],
    }

def save_training_history(history):
    """Save training history"""
    with open(TRAINING_HISTORY, 'wb') as f:
        pickle.dump(history, f)

def train_incremental_model(new_user_csv=None):
    """
    Train or retrain the universal model with all available data
    
    Args:
        new_user_csv: Optional path to a new user's CSV to add to training
    """
    print("=" * 80)
    print("INCREMENTAL UNIVERSAL MODEL TRAINING")
    print("=" * 80)
    print()
    
    # Load training history
    history = load_training_history()
    
    print("📊 Training History:")
    if history['trained_users']:
        print(f"   Total users trained: {len(history['trained_users'])}")
        print(f"   Last training: {history['training_dates'][-1]}")
        print(f"   Last accuracy: {history['accuracies'][-1]:.2%}")
        print(f"   Total transactions: {history['total_transactions'][-1]:,}")
    else:
        print("   No previous training found - creating initial model")
    print()
    
    # Step 1: Load main dataset
    print("📂 Step 1: Loading all user data...")
    df = pd.read_csv(TRANSACTIONS_CSV)
    # Normalize column names: new BQ schema uses message_body / timestamp
    if 'message_body' in df.columns and 'body_text' not in df.columns:
        df.rename(columns={'message_body': 'body_text'}, inplace=True)
    if 'timestamp' in df.columns and 'received_at' not in df.columns:
        df.rename(columns={'timestamp': 'received_at'}, inplace=True)
    print(f"   Main dataset: {len(df):,} transactions from {df['user_id'].nunique()} users")

    # Step 2: Add new user if provided
    if new_user_csv and os.path.exists(new_user_csv):
        print(f"   Adding new user from: {new_user_csv}")
        new_df = pd.read_csv(new_user_csv)
        # Normalize column names
        if 'message_body' in new_df.columns and 'body_text' not in new_df.columns:
            new_df.rename(columns={'message_body': 'body_text'}, inplace=True)
        if 'timestamp' in new_df.columns and 'received_at' not in new_df.columns:
            new_df.rename(columns={'timestamp': 'received_at'}, inplace=True)
        # Combine datasets
        df = pd.concat([df, new_df], ignore_index=True)
        print(f"   Combined dataset: {len(df):,} transactions from {df['user_id'].nunique()} users")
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
    print("🤖 Step 5: Training universal model with optimized hyperparameters...")
    print(f"   Using params: {BEST_HYPERPARAMETERS}")
    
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
    
    # Update training history
    print("📝 Step 7: Updating training history...")
    history['trained_users'] = df['user_id'].unique().tolist()
    history['training_dates'].append(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    history['accuracies'].append(metrics['test_accuracy'])
    history['total_transactions'].append(len(df))
    save_training_history(history)
    print("   ✅ History updated")
    print()
    
    # Print improvement
    if len(history['accuracies']) > 1:
        prev_acc = history['accuracies'][-2]
        curr_acc = history['accuracies'][-1]
        improvement = curr_acc - prev_acc
        print("📈 Model Improvement:")
        print(f"   Previous accuracy: {prev_acc:.2%}")
        print(f"   Current accuracy: {curr_acc:.2%}")
        print(f"   Change: {improvement:+.2%}")
        print()
    
    print("=" * 80)
    print("✅ INCREMENTAL TRAINING COMPLETE!")
    print("=" * 80)
    print()
    print(f"Universal model trained on {len(history['trained_users'])} users")
    print(f"Total transactions: {metrics['total_samples']:,}")
    print(f"Current accuracy: {metrics['test_accuracy']:.2%}")
    print()
    
    return metrics

if __name__ == "__main__":
    import sys
    
    # Check if new user CSV is provided
    new_user_csv = sys.argv[1] if len(sys.argv) > 1 else None
    
    if new_user_csv:
        print(f"Adding new user from: {new_user_csv}\n")
    
    train_incremental_model(new_user_csv)
