"""
Bank Account Classifier - ML Model for Bank Account Detection
Uses machine learning to distinguish real bank accounts from false positives.
"""

import os
import pandas as pd
import numpy as np
from typing import Dict, Tuple, Optional
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import cross_val_score, train_test_split
from sklearn.metrics import classification_report, confusion_matrix
try:
    from xgboost import XGBClassifier
except (ImportError, OSError, Exception):
    XGBClassifier = None
import pickle


class BankAccountClassifier:
    """
    Uses rule-based labeling to create training data, then trains a classifier.
    """
    
    def __init__(self, model_type='xgboost'):
        """
        Initialize classifier.

        Args:
            model_type: 'xgboost', 'random_forest', or 'logistic_regression'
        """
        self.model_type = model_type

        if model_type == 'xgboost':
            if XGBClassifier is None:
                raise ImportError(
                    "xgboost is not installed or failed to load. "
                    "Install it with: pip install xgboost && brew install libomp"
                )
            self.model = XGBClassifier(
                n_estimators=200,
                max_depth=8,
                learning_rate=0.1,
                random_state=42,
                scale_pos_weight=1,
                eval_metric='logloss'
            )
        elif model_type == 'random_forest':
            self.model = RandomForestClassifier(
                n_estimators=100,
                max_depth=10,
                random_state=42,
                class_weight='balanced'
            )
        else:
            self.model = LogisticRegression(
                max_iter=1000,
                random_state=42,
                class_weight='balanced'
            )
        
        self.feature_columns = None
        self.is_trained = False
    
    def create_rule_based_labels(self, df: pd.DataFrame) -> pd.Series:
        """
        Create training labels using rule-based heuristics.
        
        Returns:
            Series of 1s (real bank account) and 0s (false positive)
        """
        labels = []
        
        for idx, row in df.iterrows():
            # STRONG NEGATIVES (Definite false positives)
            
            # Demat accounts (CDSL/NSDL)
            if row.get('is_cdsl_sender', 0) == 1 or row.get('is_nsdl_sender', 0) == 1:
                labels.append(0)
                continue
            
            # Explicit demat keywords
            if row.get('has_demat_keyword', 0) == 1:
                labels.append(0)
                continue
            
            # Promotional messages
            if row.get('has_promotional_keyword', 0) == 1 and row.get('has_transaction_keyword', 0) == 0:
                labels.append(0)
                continue
            
            # Service messages (OTP, KYC, etc.)
            # Exception: known bank sender with account number → keep it (e.g. UPI PIN setup, low balance alert)
            if row.get('has_service_keyword', 0) == 1 and row.get('has_transaction_keyword', 0) == 0:
                if row.get('sender_in_bank_mapping', 0) == 1:
                    labels.append(1)
                    continue
                labels.append(0)
                continue
            
            # URL without transaction keywords - likely promotional
            if row.get('has_url', 0) == 1 and row.get('has_transaction_keyword', 0) == 0:
                # Exception: known bank sender with UTR/UPI reference
                if row.get('sender_in_bank_mapping', 0) == 1 and (row.get('has_utr', 0) == 1 or row.get('has_upi', 0) == 1):
                    labels.append(1)
                    continue
                labels.append(0)
                continue
            
            # STRONG POSITIVES (Definite real banks)
            
            # Has UTR/UPI reference number (almost always real)
            if row.get('has_utr', 0) == 1 or row.get('has_upi', 0) == 1:
                labels.append(1)
                continue
            
            # Has both debit/credit flag AND transaction keyword
            if (row.get('is_debit', 0) == 1 or row.get('is_credit', 0) == 1) and row.get('has_transaction_keyword', 0) == 1:
                labels.append(1)
                continue
            
            # Has merchant reference (UPI transactions)
            if row.get('has_merchant', 0) == 1 and row.get('has_amount', 0) == 1:
                labels.append(1)
                continue
            
            # Has timestamp + amount + balance keywords (strong signal)
            if (row.get('has_timestamp', 0) == 1 and 
                row.get('has_amount', 0) == 1 and 
                row.get('has_balance_keyword', 0) == 1):
                labels.append(1)
                continue
            
            # DEFAULT: If uncertain, use more lenient criteria
            # Give benefit of doubt to messages from known banks
            
            # Known bank sender with ANY bank-related signal - likely real
            # (account numbers already filtered in pipeline, so known bank + any signal = keep)
            if row.get('sender_in_bank_mapping', 0) == 1:
                if (row.get('has_transaction_keyword', 0) == 1 or
                    row.get('is_debit', 0) == 1 or
                    row.get('is_credit', 0) == 1 or
                    row.get('has_timestamp', 0) == 1 or
                    row.get('has_balance_keyword', 0) == 1 or
                    row.get('has_amount', 0) == 1):
                    labels.append(1)
                    continue
                # Known bank sender with no signals at all — still keep
                # (if it reached here, it passed all negative filters above)
                labels.append(1)
                continue
            
            # Has multiple transaction indicators
            if (row.get('transaction_keyword_count', 0) >= 1 and 
                row.get('has_amount', 0) == 1 and
                row.get('has_timestamp', 0) == 1):
                labels.append(1)
                continue
                
            # Everything else - mark as uncertain/false positive
            labels.append(0)
        
        return pd.Series(labels, index=df.index)
    
    def train(self, df: pd.DataFrame) -> Dict:
        """
        Train the classifier using rule-based labels.
        
        Args:
            df: DataFrame with features already extracted
            
        Returns:
            Dictionary with training metrics
        """
        # Create labels
        y = self.create_rule_based_labels(df)
        
        # Select feature columns (exclude metadata columns)
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        exclude_cols = ['user_id', 'id', 'received_at', 'hyphen_count', 'should_exclude', 'balance', 'label']
        self.feature_columns = [col for col in numeric_cols if col not in exclude_cols]
        
        # Prepare features
        X = df[self.feature_columns].fillna(0)
        
        # Train-test split
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42, stratify=y
        )
        
        # Train model
        self.model.fit(X_train, y_train)
        self.is_trained = True
        
        # Evaluate
        y_pred = self.model.predict(X_test)
        
        # Collect metrics
        metrics = {
            'train_accuracy': self.model.score(X_train, y_train),
            'test_accuracy': self.model.score(X_test, y_test),
            'confusion_matrix': confusion_matrix(y_test, y_pred),
            'classification_report': classification_report(y_test, y_pred),
            'total_samples': len(df),
            'positive_samples': int(y.sum()),
            'negative_samples': int((~y.astype(bool)).sum()),
        }
        
        # Cross-validation
        cv_scores = cross_val_score(self.model, X, y, cv=5)
        metrics['cv_scores'] = cv_scores
        metrics['cv_mean'] = cv_scores.mean()
        metrics['cv_std'] = cv_scores.std()
        
        # Feature importance (for tree-based models)
        if self.model_type in ('random_forest', 'xgboost'):
            importances = self.model.feature_importances_
            feature_importance = pd.DataFrame({
                'feature': self.feature_columns,
                'importance': importances
            }).sort_values('importance', ascending=False)
            metrics['feature_importance'] = feature_importance
        
        return metrics
    
    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """
        Predict whether accounts are real or false positives.
        
        Returns:
            Array of 1s (real) and 0s (false positive)
        """
        if not self.is_trained:
            raise ValueError("Model must be trained before prediction")
        
        # Use same feature columns as training
        X = df[self.feature_columns].fillna(0)
        predictions = self.model.predict(X)
        
        return predictions
    
    def predict_proba(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Get prediction probabilities.
        
        Returns:
            DataFrame with columns 'prob_false_positive' and 'prob_real_bank'
        """
        if not self.is_trained:
            raise ValueError("Model must be trained before prediction")
        
        X = df[self.feature_columns].fillna(0)
        probas = self.model.predict_proba(X)
        
        return pd.DataFrame({
            'prob_false_positive': probas[:, 0],
            'prob_real_bank': probas[:, 1]
        })
    
    def save_model(self, path: str):
        """Save trained model to disk"""
        if not self.is_trained:
            raise ValueError("Model must be trained before saving")
        
        model_data = {
            'model': self.model,
            'feature_columns': self.feature_columns,
            'model_type': self.model_type
        }
        
        with open(path, 'wb') as f:
            pickle.dump(model_data, f)
    
    def load_model(self, path: str):
        """Load trained model from disk"""
        with open(path, 'rb') as f:
            data = pickle.load(f)
        
        self.model = data['model']
        self.feature_columns = data['feature_columns']
        self.model_type = data['model_type']
        self.is_trained = True

    def retrain_with_corrections(self, df: pd.DataFrame, corrections: pd.DataFrame,
                                  save_path: Optional[str] = None) -> Dict:
        """
        Retrain the model using user corrections as ground-truth labels.

        This is the core of the active learning loop: past predictions are
        overridden by human-verified labels, and the model is retrained on the
        combined dataset.

        Args:
            df: DataFrame with features (same schema used during initial training).
            corrections: DataFrame with at least 'id' and 'label' columns, where
                         'label' is the user-corrected ground truth (1 = real, 0 = false positive).
            save_path: If provided, save the retrained model to this path.

        Returns:
            Dictionary with training metrics (same format as train()).
        """
        # Start with rule-based labels
        y = self.create_rule_based_labels(df)

        # Override with user corrections where available
        if 'id' in df.columns and 'id' in corrections.columns:
            correction_map = corrections.set_index('id')['label']
            for idx, row in df.iterrows():
                row_id = row['id']
                if row_id in correction_map.index:
                    y.at[idx] = correction_map[row_id]
        elif 'label' in corrections.columns:
            # Fallback: corrections indexed the same as df
            y.update(corrections['label'])

        # Select feature columns
        if self.feature_columns is None:
            numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
            exclude_cols = ['user_id', 'id', 'received_at', 'hyphen_count',
                            'should_exclude', 'balance', 'label']
            self.feature_columns = [col for col in numeric_cols if col not in exclude_cols]

        X = df[self.feature_columns].fillna(0)

        # Guard: if only one class present, skip retraining (can't stratify / fit binary model)
        unique_classes = y.unique()
        if len(unique_classes) < 2:
            print(f'   ⚠️  Skipping retrain: only class {unique_classes.tolist()} in combined labels '
                  f'(need both 0 and 1). Pre-trained model kept as-is.')
            return {
                'train_accuracy': None,
                'test_accuracy': None,
                'confusion_matrix': None,
                'classification_report': 'Skipped — single class in dataset',
                'total_samples': len(df),
                'corrected_samples': len(corrections),
                'positive_samples': int(y.sum()),
                'negative_samples': int((~y.astype(bool)).sum()),
                'cv_mean': None,
                'cv_std': None,
            }

        # Train-test split
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42, stratify=y
        )

        self.model.fit(X_train, y_train)
        self.is_trained = True

        y_pred = self.model.predict(X_test)

        metrics = {
            'train_accuracy': self.model.score(X_train, y_train),
            'test_accuracy': self.model.score(X_test, y_test),
            'confusion_matrix': confusion_matrix(y_test, y_pred),
            'classification_report': classification_report(y_test, y_pred),
            'total_samples': len(df),
            'corrected_samples': len(corrections),
            'positive_samples': int(y.sum()),
            'negative_samples': int((~y.astype(bool)).sum()),
        }

        cv_scores = cross_val_score(self.model, X, y, cv=5)
        metrics['cv_mean'] = cv_scores.mean()
        metrics['cv_std'] = cv_scores.std()

        if self.model_type in ('random_forest', 'xgboost'):
            importances = self.model.feature_importances_
            metrics['feature_importance'] = pd.DataFrame({
                'feature': self.feature_columns,
                'importance': importances
            }).sort_values('importance', ascending=False)

        if save_path:
            self.save_model(save_path)

        return metrics


def create_training_dataset(predictions_path: str = 'all_predictions_history.csv',
                            corrections_path: str = 'user_corrections.csv',
                            model_save_path: str = 'models/classifier_v2.pkl') -> Dict:
    """
    Active learning loop: collect past predictions and user corrections,
    build a labeled dataset, retrain, and save the improved model.

    Args:
        predictions_path: CSV with all historical predictions (must include features).
        corrections_path: CSV with user corrections ('id' + 'label' columns).
        model_save_path: Where to save the retrained model.

    Returns:
        Training metrics from the retrained model.
    """
    if not os.path.exists(predictions_path):
        raise FileNotFoundError(f"Predictions file not found: {predictions_path}")
    if not os.path.exists(corrections_path):
        raise FileNotFoundError(f"Corrections file not found: {corrections_path}")

    old_predictions = pd.read_csv(predictions_path)
    corrections = pd.read_csv(corrections_path)

    print(f"Loaded {len(old_predictions)} predictions, {len(corrections)} corrections")

    os.makedirs(os.path.dirname(model_save_path), exist_ok=True)

    classifier = BankAccountClassifier()
    metrics = classifier.retrain_with_corrections(
        old_predictions, corrections, save_path=model_save_path
    )

    print(f"Retrained model saved to {model_save_path}")
    print(f"Test accuracy: {metrics['test_accuracy']:.2%}")
    print(f"CV mean: {metrics['cv_mean']:.2%} (+/- {metrics['cv_std']:.2%})")
    print(f"Corrected samples used: {metrics['corrected_samples']}")

    return metrics
