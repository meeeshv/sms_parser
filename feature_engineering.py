"""
Feature Engineering Module for Bank Account Classification
Extracts features from SMS messages to distinguish real bank accounts from false positives.
"""

import re
from typing import Dict, List
import pandas as pd


class BankAccountFeatureExtractor:
    """Extract features from SMS messages for bank account classification"""
    
    def __init__(self, bank_mapping: Dict[str, str] = None):
        """
        Initialize feature extractor.
        
        Args:
            bank_mapping: Dictionary mapping sender IDs to bank names
        """
        self.bank_mapping = bank_mapping or {}
        
        # Define keyword groups
        self.transaction_keywords = [
            'debited', 'credited', 'withdrawn', 'deposited', 'transferred',
            'debit', 'credit', 'withdrawal', 'deposit', 'transfer',
            'paid', 'received', 'sent', 'transaction', 'txn',
            'dr', 'cr', 'dr.', 'cr.',  # Bank-specific abbreviations
            'trn', 'trans', 'pymt', 'payment', 'stmt', 'statement',
            'spent', 'purchase', 'refund', 'reversed'
        ]
        
        self.balance_keywords = [
            'bal', 'balance', 'avl bal', 'available bal', 'available balance',
            'curr bal', 'current balance', 'remaining balance', 'avl.bal',
            'a/c bal', 'ac bal', 'eff bal', 'effective balance'
        ]
        
        self.amount_keywords = [
            'rs', 'rs.', 'inr', 'rupees', 'amount', 'amt', 'amnt', 'val'
        ]
        
        # Demat/Investment keywords (these indicate NOT a bank account)
        self.demat_keywords = [
            'demat', 'cdsl', 'nsdl', 'holdings', 'shares', 'equity',
            'derivative', 'portfolio', 'investment', 'stock', 'mutual fund',
            'securities', 'bse', 'nse', 'ipo', 'nav', 'folio'
        ]
        
        # Promotional keywords (indicate NOT a transaction)
        self.promotional_keywords = [
            'offer', 'click here', 'apply now', 'limited time', 'hurry',
            'cashback', 'rewards', 'gift', 'discount', 'sale', 'deal',
            'upgrade', 'exclusive', 'congrats', 'congratulations', 'won',
            'loan approval', 'pre-approved', 'eligible'
        ]
        
        # Service keywords (OTP, KYC, etc.)
        self.service_keywords = [
            'otp', 'one time password', 'verification code', 'verify',
            'kyc', 'update', 'activate', 'registration', 'nominee',
            'mpin', 'password', 'username', 'login', 'access code'
        ]
    
    def extract_features(self, text: str, sender: str = '', clean_sender: str = '') -> Dict:
        """
        Extract features from SMS text for classification.
        
        Args:
            text: SMS body text
            sender: Sender ID (e.g., AD-HDFCBK)
            clean_sender: Cleaned sender name (e.g., HDFCBK)
            
        Returns:
            Dictionary of extracted features
        """
        text_lower = str(text).lower()
        features = {}
        
        # Text length stats
        features['text_length'] = len(text)
        features['word_count'] = len(text.split())
        
        # Keyword presence
        features['has_transaction_keyword'] = int(any(kw in text_lower for kw in self.transaction_keywords))
        features['has_balance_keyword'] = int(any(kw in text_lower for kw in self.balance_keywords))
        features['has_amount'] = int(any(kw in text_lower for kw in self.amount_keywords))
        
        # Negative signal keywords
        features['has_demat_keyword'] = int(any(kw in text_lower for kw in self.demat_keywords))
        features['has_promotional_keyword'] = int(any(kw in text_lower for kw in self.promotional_keywords))
        features['has_service_keyword'] = int(any(kw in text_lower for kw in self.service_keywords))
        
        # Keyword counts (density)
        features['transaction_keyword_count'] = sum(1 for kw in self.transaction_keywords if kw in text_lower)
        features['balance_keyword_count'] = sum(1 for kw in self.balance_keywords if kw in text_lower)
        
        # Check if sender is a known bank
        # Use exact match or substring match
        is_known_bank = 0
        if clean_sender in self.bank_mapping:
            is_known_bank = 1
        elif sender:  # Check if sender is not None
            # Check partial match (e.g. HDFC in AD-HDFCBN)
            for code in self.bank_mapping:
                if code in sender:
                    is_known_bank = 1
                    break
        
        features['sender_in_bank_mapping'] = is_known_bank
        
        # Specific sender checks (handle None sender)
        sender_lower = sender.lower() if sender else ''
        features['is_cdsl_sender'] = int('cdsl' in sender_lower)
        features['is_nsdl_sender'] = int('nsdl' in sender_lower)
        features['is_unknown_fintech'] = int(not is_known_bank and ('pay' in sender_lower or 'fin' in sender_lower))

        # DLT sender type code (last segment after final hyphen: S/T/P/G)
        # -T = Transactional (strongest real-transaction signal)
        # -S = Service       (mix of OTP and real transactions)
        # -P = Promotional   (almost always noise)
        # -G = Government    (utility/tax, usually real)
        sender_parts = sender.split('-') if sender else []
        sender_type = sender_parts[-1].upper() if len(sender_parts) >= 2 else ''
        # Only treat as a type code if it's a single letter (S/T/P/G)
        if len(sender_type) != 1:
            sender_type = ''
        features['is_transactional_type'] = int(sender_type == 'T')
        features['is_service_type']       = int(sender_type == 'S')
        features['is_promotional_type']   = int(sender_type == 'P')
        
        # --- NEW FEATURES ---
        
        # Pattern features
        features['has_timestamp'] = int(bool(re.search(r'\d{1,2}:\d{2}', text)))
        features['has_date'] = int(bool(re.search(r'\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)', text_lower)))
        
        # Transaction specific
        features['is_debit'] = int(any(kw in text_lower for kw in ['debit', 'dr', 'withdrawn', 'sent', 'spent', 'paid']))
        features['is_credit'] = int(any(kw in text_lower for kw in ['credit', 'cr', 'deposit', 'received', 'refund']))
        
        # Reference numbers
        features['has_utr'] = int('utr' in text_lower)
        features['has_ref_no'] = int(any(kw in text_lower for kw in ['ref no', 'ref number', 'txn id', 'reference', 'ref:']))
        
        # Merchant / UPI
        features['has_merchant'] = int(any(kw in text_lower for kw in ['merchant', 'vpa', 'at ', 'to ']))
        features['has_upi'] = int('@' in text and ('upi' in text_lower or '@ybl' in text_lower or '@paytm' in text_lower or '@okhdfc' in text_lower))
        
        # Structure
        features['has_url'] = int(bool(re.search(r'http[s]?://|www\.', text_lower)))
        features['uppercase_ratio'] = sum(1 for c in text if c.isupper()) / max(len(text), 1) if text else 0
        
        # Amount specific
        amount_match = re.search(r'(?:rs\.?|inr)\s*([0-9,]+\.?\d*)', text_lower)
        features['amount_has_decimals'] = 0
        features['amount_has_commas'] = 0
        features['amount_value'] = 0.0
        features['is_round_amount'] = 0
        features['amount_above_1000'] = 0
        features['amount_above_10000'] = 0
        if amount_match:
            amt_str = amount_match.group(1)
            features['amount_has_decimals'] = int('.' in amt_str)
            features['amount_has_commas'] = int(',' in amt_str)
            try:
                amt_val = float(amt_str.replace(',', ''))
                features['amount_value'] = amt_val
                features['is_round_amount'] = int(amt_val % 1 == 0)
                features['amount_above_1000'] = int(amt_val >= 1000)
                features['amount_above_10000'] = int(amt_val >= 10000)
            except ValueError:
                pass

        # SMS length band — real bank SMS are typically 80-200 chars
        features['is_short_sms'] = int(len(text) < 50)
        features['is_long_sms']  = int(len(text) > 300)

        return features
    
    def extract_features_batch(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Extract features for multiple messages in batch.
        
        Args:
            df: DataFrame with columns: body_text, sender, clean_sender
            
        Returns:
            DataFrame with feature columns added
        """
        feature_list = []
        
        for _, row in df.iterrows():
            features = self.extract_features(
                text=row.get('body_text', ''),
                sender=row.get('sender', ''),
                clean_sender=row.get('clean_sender', '')
            )
            feature_list.append(features)
        
        # Convert to DataFrame
        features_df = pd.DataFrame(feature_list)
        
        # Combine with original DataFrame
        result_df = pd.concat([df.reset_index(drop=True), features_df], axis=1)
        
        return result_df


def test_feature_extraction():
    """Test feature extraction with sample messages"""
    
    # Sample bank mapping
    bank_mapping = {
        'HDFCBK': 'HDFC Bank',
        'SBIBNK': 'State Bank of India',
        'CDSLTX': 'CDSL',  # This is NOT a bank
    }
    
    extractor = BankAccountFeatureExtractor(bank_mapping)
    
    test_cases = [
        {
            'text': 'Rs 500 debited from A/C XXXX1234. Avl Bal: Rs 10,000',
            'sender': 'XX-HDFCBK-YY',
            'clean_sender': 'HDFCBK',
            'label': 'REAL BANK ACCOUNT'
        },
        {
            'text': 'Your Demat A/c XXXX2766 holdings updated. CDSL',
            'sender': 'XX-CDSLTX-YY',
            'clean_sender': 'CDSLTX',
            'label': 'DEMAT ACCOUNT (FALSE POSITIVE)'
        },
        {
            'text': 'OTP for HDFC Bank: 123456. Do not share.',
            'sender': 'XX-HDFCBK-YY',
            'clean_sender': 'HDFCBK',
            'label': 'OTP MESSAGE (NOT TRANSACTION)'
        },
        {
            'text': 'Special offer! Get 10% cashback on A/C XXXX9999',
            'sender': 'XX-SLCEIT-YY',
            'clean_sender': 'SLCEIT',
            'label': 'PROMOTIONAL (FALSE POSITIVE)'
        }
    ]
    
    print("Feature Extraction Test:\n")
    print("=" * 100)
    
    for test in test_cases:
        features = extractor.extract_features(
            text=test['text'],
            sender=test['sender'],
            clean_sender=test['clean_sender']
        )
        
        print(f"\nMessage: {test['text'][:60]}...")
        print(f"Expected Label: {test['label']}")
        print(f"\nKey Features:")
        print(f"  - Sender in bank mapping: {features['sender_in_bank_mapping']}")
        print(f"  - Has transaction keyword: {features['has_transaction_keyword']}")
        print(f"  - Has balance keyword: {features['has_balance_keyword']}")
        print(f"  - Has demat keyword: {features['has_demat_keyword']}")
        print(f"  - Has promotional keyword: {features['has_promotional_keyword']}")
        print(f"  - Has service keyword: {features['has_service_keyword']}")
        print(f"  - Is CDSL sender: {features['is_cdsl_sender']}")
        print("-" * 100)


if __name__ == "__main__":
    test_feature_extraction()
