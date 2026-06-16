"""
Enhanced Account Number Extraction Module
Provides comprehensive regex patterns to extract bank account numbers in various formats.
"""

import re
from typing import Optional, List, Tuple


def extract_account_number_enhanced(text: str) -> Optional[str]:
    """
    Extract account number from transaction message using enhanced patterns.
    
    Supports formats:
    - A/C XXXX1234, A/c XXXX1234, a/c XXXX1234
    - A/C No. XXXX1234, A/c No XXXX1234
    - Account XXXX1234, Account No. XXXX1234
    - AC XXXX1234, Ac No XXXX1234
    - Full account numbers (8-18 digits)
    - Various masking patterns: XXXX, ****, XX
    
    Args:
        text: SMS message text
        
    Returns:
        Standardized account number in format XXXX1234 or None if not found
    """
    text_lower = str(text).lower()
    
    # Pattern 1: A/C variations with masked numbers
    # Matches: A/C XXXX1234, A/c No. XXXX1234, a/c no XXXX1234, etc.
    # Also matches 6-digit visible portions like XXXXX516210
    patterns_masked = [
        r'a/c\s*(?:no\.?|number)?\s*[x*]+(\d{4,8})',
        r'account\s*(?:no\.?|number)?\s*[x*]+(\d{4,8})',
        r'ac\s*(?:no\.?|number)?\s*[x*]+(\d{4,8})',
        r'acct\s*(?:no\.?|number)?\s*[x*]+(\d{4,8})',
        r'a/c\s*[x*]+([\d]{4,8})',
        r'account\s*[x*]+([\d]{4,8})',
    ]
    
    # Try masked patterns first (higher priority)
    for pattern in patterns_masked:
        match = re.search(pattern, text_lower)
        if match:
            return f"XXXX{match.group(1)}"
    
    # Pattern 2: Full account numbers (8-18 digits)
    # Used when account is not masked
    # Matches: A/C 12345678, Account No. 1234567890, etc.
    patterns_full = [
        r'a/c\s*(?:no\.?|number)?\s*(\d{8,18})',
        r'account\s*(?:no\.?|number)?\s*(\d{8,18})',
        r'ac\s*(?:no\.?|number)?\s*(\d{8,18})',
        r'acct\s*(?:no\.?|number)?\s*(\d{8,18})',
    ]
    
    for pattern in patterns_full:
        match = re.search(pattern, text_lower)
        if match:
            # Return last 4 digits in masked format for consistency
            full_account = match.group(1)
            return f"XXXX{full_account[-4:]}"
    
    # Pattern 3: Alternative formats
    # Some banks use: "Acnt XXXX1234", "A/c: XXXX1234", etc.
    patterns_alternative = [
        r'acnt\s*[:\-]?\s*[x*]+(\d{4,8})',
        r'accnt\s*[:\-]?\s*[x*]+(\d{4,8})',
        r'acc\s*[:\-]?\s*[x*]+(\d{4,8})',
    ]
    
    for pattern in patterns_alternative:
        match = re.search(pattern, text_lower)
        if match:
            return f"XXXX{match.group(1)}"
    
    return None


def extract_all_account_candidates(text: str) -> List[str]:
    """
    Extract all potential account number candidates from text.
    Useful for debugging and analysis.
    
    Args:
        text: SMS message text
        
    Returns:
        List of all potential account numbers found
    """
    candidates = []
    text_lower = str(text).lower()
    
    # All possible patterns
    all_patterns = [
        r'a/c\s*(?:no\.?|number)?\s*([x*]+\d{4,8})',
        r'account\s*(?:no\.?|number)?\s*([x*]+\d{4,8})',
        r'ac\s*(?:no\.?|number)?\s*([x*]+\d{4,8})',
        r'a/c\s*(?:no\.?|number)?\s*(\d{8,18})',
        r'account\s*(?:no\.?|number)?\s*(\d{8,18})',
    ]
    
    for pattern in all_patterns:
        matches = re.findall(pattern, text_lower)
        candidates.extend(matches)
    
    return list(set(candidates))  # Remove duplicates


def is_likely_crn_or_reference(text: str) -> bool:
    """
    Check if the account number is likely a CRN or reference number instead of account.
    
    Args:
        text: SMS message text
        
    Returns:
        True if likely CRN/reference, False otherwise
    """
    text_lower = str(text).lower()
    
    # CRITICAL: If the message is clearly transactional, don't flag as CRN
    # even if it contains a reference number (banks often include both)
    transactional_keywords = ['credited', 'debited', 'avl bal', 'bal is', 'balance is']
    if any(kw in text_lower for kw in transactional_keywords):
        return False

    # Keywords indicating CRN or reference numbers
    crn_indicators = [
        'crn', 'customer reference number', 'customer reference no',
        'ref no', 'reference no', 'reference number',
        'application no', 'application number',
        'request no', 'request number',
        'txn ref', 'transaction reference',
        'retrieval reference number'
    ]
    
    # Only mark as CRN if the keyword explicitly appears
    for indicator in crn_indicators:
        if indicator in text_lower:
            return True
    
    # Additional check: if it has "utr" or "rrn" explicitly mentioned
    if re.search(r'\b(utr|rrn)\s*:?\s*\d+', text_lower):
        return True
    
    return False


def is_likely_non_transactional_account(text: str) -> bool:
    """
    Check if the account is likely a non-transactional account (loan, deposit, etc.)
    instead of a regular savings/current account.
    
    Args:
        text: SMS message text
        
    Returns:
        True if likely non-transactional account, False otherwise
    """
    text_lower = str(text).lower()
    
    # Keywords indicating LOAN accounts (not bank accounts)
    loan_indicators = [
        'loan', 'emi', 'emis', 'installment', 'instalment',
        'personal loan', 'home loan', 'car loan', 'education loan',
        'loan account', 'loan a/c', 'loan ac',
        'repayment', 'principal', 'interest',
        'disbursement', 'disburse', 'sanction',
        'overdraft', 'od account', 'od a/c',
        'credit limit', 'outstanding', 'overdue',
        'tenure', 'foreclosure', 'pre-closure',
        'loan amount', 'loan disbur', 'loan sanction'
    ]
    
    # Keywords indicating DEPOSIT accounts (not bank accounts)
    deposit_indicators = [
        'term deposit', 'fixed deposit', 'recurring deposit',
        'fd account', 'rd account', 'td account',
        'term dep', 'fixed dep', 'recurring dep',
        'maturity', 'maturing', 'matured',
        'auto rolled over', 'auto renewal', 'auto renew',
        'deposit a/c', 'deposit ac', 'deposit account'
    ]
    
    # Check for loan keywords
    for indicator in loan_indicators:
        if indicator in text_lower:
            return True
    
    # Check for deposit keywords
    for indicator in deposit_indicators:
        if indicator in text_lower:
            return True
    
    return False


# Keep old function name for backward compatibility
def is_likely_loan_account(text: str) -> bool:
    """Backward compatibility wrapper"""
    return is_likely_non_transactional_account(text)


def test_patterns():
    """Test the enhanced patterns with sample messages"""
    test_messages = [
        "Rs 500 debited from A/C XXXX1234 on 01-Jan. Avl Bal: Rs 10,000",
        "Amount credited to Account No. XXXX5678. Balance: Rs 5000",
        "Debit of Rs 200 from a/c no XXXX9999",
        "Your A/C 12345678 has been credited with Rs 1000",
        "Account No 1234567890123456 debited Rs 500",
        "Acct XXXX4321 credited Rs 100",
        "CRN XXXX8888 - Your application is approved",
    ]
    
    print("Testing Enhanced Account Extraction:\n")
    for msg in test_messages:
        account = extract_account_number_enhanced(msg)
        is_crn = is_likely_crn_or_reference(msg)
        print(f"Message: {msg[:60]}...")
        print(f"Account: {account}")
        print(f"Is CRN: {is_crn}")
        print("-" * 80)


if __name__ == "__main__":
    test_patterns()
