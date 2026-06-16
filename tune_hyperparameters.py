"""
Hyperparameter Tuning for XGBoost Classifier
Finds optimal parameters to maximize model accuracy and generalization
"""

import pandas as pd
import os
import numpy as np
from datetime import datetime

# Import modules
from enhanced_account_extraction import extract_account_number_enhanced, is_likely_crn_or_reference, is_likely_loan_account
from feature_engineering import BankAccountFeatureExtractor
from bank_account_classifier import BankAccountClassifier
from bank_analyzer_hybrid import BANK_MAPPING

from sklearn.model_selection import GridSearchCV, RandomizedSearchCV
from xgboost import XGBClassifier

# Configuration
TRANSACTIONS_CSV = '/Users/gauravshukla/transactions.csv'
OUTPUT_MODEL = 'models/optimized_classifier.pkl'
TUNING_REPORT = 'hyperparameter_tuning_report.txt'

# Search strategy: 'grid' or 'random'
SEARCH_STRATEGY = 'random'  # Faster for large parameter space
N_ITER = 50  # Number of random combinations to try

print("=" * 80)
print("HYPERPARAMETER TUNING - XGBOOST CLASSIFIER")
print("=" * 80)
print()

# Step 1: Load and prepare data (reuse logic from train_universal_model.py)
print("📂 Step 1: Loading dataset...")
df = pd.read_csv(TRANSACTIONS_CSV)
# Normalize column names: new BQ schema uses message_body / timestamp
if 'message_body' in df.columns and 'body_text' not in df.columns:
    df.rename(columns={'message_body': 'body_text'}, inplace=True)
if 'timestamp' in df.columns and 'received_at' not in df.columns:
    df.rename(columns={'timestamp': 'received_at'}, inplace=True)
print(f"   Loaded {len(df):,} transactions from {df['user_id'].nunique()} users")

# Parse sender
def extract_clean_sender(sender_raw):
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

# Step 2: Use sender column directly (no JSON parsing needed)
print("🔍 Step 2: Processing sender column...")
df['sender'] = df['sender'].fillna('')
df['clean_sender'] = df['sender'].apply(extract_clean_sender)

# Extract accounts
print("💰 Step 3: Extracting accounts...")
df['account_number'] = df['body_text'].apply(extract_account_number_enhanced)
df['is_crn'] = df['body_text'].apply(is_likely_crn_or_reference)
df = df[~df['is_crn']].copy()
df['is_loan'] = df['body_text'].apply(is_likely_loan_account)
df = df[~df['is_loan']].copy()
df = df[df['account_number'].notna()].copy()

print(f"   Found {len(df):,} messages with accounts")

# Feature engineering
print("🧠 Step 4: Extracting features...")
extractor = BankAccountFeatureExtractor(BANK_MAPPING)
df = extractor.extract_features_batch(df)

# Create labels
print("🏷️  Step 5: Creating training labels...")
classifier_temp = BankAccountClassifier(model_type='xgboost')
y = classifier_temp.create_rule_based_labels(df)

# Prepare features
numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
exclude_cols = ['user_id', 'id', 'received_at', 'hyphen_count', 'should_exclude', 'balance', 'label']
feature_columns = [col for col in numeric_cols if col not in exclude_cols]
X = df[feature_columns].fillna(0)

print(f"   Features: {len(feature_columns)}")
print(f"   Samples: {len(X):,}")
print(f"   Positive (real banks): {y.sum():,}")
print(f"   Negative (false positives): {(~y.astype(bool)).sum():,}")
print()

# Step 6: Define parameter grid
print("⚙️  Step 6: Defining hyperparameter search space...")

if SEARCH_STRATEGY == 'grid':
    # Grid Search: exhaustive but slower
    param_grid = {
        'n_estimators': [100, 200, 300],
        'max_depth': [6, 8, 10, 12],
        'learning_rate': [0.01, 0.05, 0.1, 0.15],
        'subsample': [0.7, 0.8, 0.9, 1.0],
        'colsample_bytree': [0.7, 0.8, 0.9, 1.0],
        'min_child_weight': [1, 3, 5],
        'gamma': [0, 0.1, 0.2],
    }
    search_type = "Grid Search"
    total_combinations = np.prod([len(v) for v in param_grid.values()])
    print(f"   Strategy: Grid Search (exhaustive)")
    print(f"   Total combinations: {total_combinations:,}")
else:
    # Random Search: sample from distributions
    param_distributions = {
        'n_estimators': [100, 150, 200, 250, 300, 400],
        'max_depth': [4, 6, 8, 10, 12, 15],
        'learning_rate': [0.01, 0.03, 0.05, 0.07, 0.1, 0.15, 0.2],
        'subsample': [0.6, 0.7, 0.8, 0.9, 1.0],
        'colsample_bytree': [0.6, 0.7, 0.8, 0.9, 1.0],
        'min_child_weight': [1, 2, 3, 5, 7],
        'gamma': [0, 0.05, 0.1, 0.2, 0.3],
        'reg_alpha': [0, 0.01, 0.1, 1],
        'reg_lambda': [0.5, 1, 1.5, 2],
    }
    param_grid = param_distributions
    search_type = f"Random Search (n_iter={N_ITER})"
    print(f"   Strategy: Random Search")
    print(f"   Iterations: {N_ITER}")

print()

# Step 7: Run hyperparameter search
print("🔬 Step 7: Running hyperparameter search...")
print("   ⏰ This may take 15-30 minutes depending on data size...")
print()

base_model = XGBClassifier(
    random_state=42,
    eval_metric='logloss',
    tree_method='hist',  # Faster for large datasets
    n_jobs=-1  # Use all CPU cores
)

if SEARCH_STRATEGY == 'grid':
    search = GridSearchCV(
        base_model,
        param_grid,
        cv=5,
        scoring='accuracy',
        n_jobs=-1,
        verbose=2,
        return_train_score=True
    )
else:
    search = RandomizedSearchCV(
        base_model,
        param_distributions,
        n_iter=N_ITER,
        cv=5,
        scoring='accuracy',
        n_jobs=-1,
        verbose=2,
        random_state=42,
        return_train_score=True
    )

# Fit
search.fit(X, y)

print()
print("=" * 80)
print("✅ TUNING COMPLETE!")
print("=" * 80)
print()

# Step 8: Results
best_params = search.best_params_
best_score = search.best_score_
best_model = search.best_estimator_

print("🏆 Best Parameters:")
for param, value in sorted(best_params.items()):
    print(f"   {param}: {value}")
print()
print(f"📊 Best CV Accuracy: {best_score:.4f} ({best_score:.2%})")
print()

# Get top 5 configurations
results_df = pd.DataFrame(search.cv_results_)
results_df = results_df.sort_values('rank_test_score')
top_5 = results_df.head(5)[['params', 'mean_test_score', 'std_test_score', 'mean_train_score']]

print("🥇 Top 5 Configurations:")
for idx, row in top_5.iterrows():
    print(f"\n   Rank {row.name + 1}:")
    print(f"      CV Score: {row['mean_test_score']:.4f} (±{row['std_test_score']:.4f})")
    print(f"      Train Score: {row['mean_train_score']:.4f}")
    print(f"      Params: {row['params']}")

print()

# Step 9: Save optimized model
print("💾 Step 8: Saving optimized model...")
os.makedirs(os.path.dirname(OUTPUT_MODEL), exist_ok=True)

# Create classifier with best params and save
optimized_classifier = BankAccountClassifier(model_type='xgboost')
optimized_classifier.model = best_model
optimized_classifier.feature_columns = feature_columns
optimized_classifier.is_trained = True
optimized_classifier.save_model(OUTPUT_MODEL)

print(f"   ✅ Model saved: {OUTPUT_MODEL}")
print()

# Step 10: Generate report
print("📝 Step 9: Generating report...")
with open(TUNING_REPORT, 'w') as f:
    f.write("HYPERPARAMETER TUNING REPORT\n")
    f.write("=" * 80 + "\n\n")
    f.write(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    f.write(f"Search Strategy: {search_type}\n")
    f.write(f"Training Samples: {len(X):,}\n")
    f.write(f"Number of Users: {df['user_id'].nunique()}\n\n")
    
    f.write("BEST PARAMETERS\n")
    f.write("-" * 80 + "\n")
    for param, value in sorted(best_params.items()):
        f.write(f"{param:25s}: {value}\n")
    f.write(f"\nBest CV Accuracy: {best_score:.4f} ({best_score:.2%})\n\n")
    
    f.write("TOP 5 CONFIGURATIONS\n")
    f.write("-" * 80 + "\n")
    for idx, row in top_5.iterrows():
        f.write(f"\nRank {idx + 1}:\n")
        f.write(f"  CV Score: {row['mean_test_score']:.4f} (±{row['std_test_score']:.4f})\n")
        f.write(f"  Train Score: {row['mean_train_score']:.4f}\n")
        f.write(f"  Params: {row['params']}\n")
    
    f.write("\n" + "=" * 80 + "\n")
    f.write("To use the optimized model, update bank_analyzer_hybrid.py:\n")
    f.write(f"UNIVERSAL_MODEL = '{OUTPUT_MODEL}'\n")

print(f"   ✅ Report saved: {TUNING_REPORT}")
print()

print("=" * 80)
print("🎉 OPTIMIZATION COMPLETE!")
print("=" * 80)
print()
print(f"Best accuracy: {best_score:.2%}")
print(f"Optimized model: {OUTPUT_MODEL}")
print(f"Detailed report: {TUNING_REPORT}")
print()
print("Next steps:")
print("1. Review the tuning report")
print("2. Update bank_analyzer_hybrid.py to use optimized_classifier.pkl")
print("3. Test on new users to validate improvement")
