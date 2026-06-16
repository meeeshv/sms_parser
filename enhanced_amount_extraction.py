"""
Enhanced Amount Extraction Module
Extracts transaction amounts from SMS text with support for various currency formats.
"""

import re
from typing import Optional, Tuple

def extract_amount(text: str) -> Optional[float]:
    """
    Extract transaction amount from text.
    Handles 'Rs.', 'INR', commas, and suffixes like 'Cr'/'Dr'.
    
    Args:
        text: SMS message text
        
    Returns:
        Extracted amount as float or None
    """
    text_lower = str(text).lower()
    
    # regex patterns for amount
    # 1. Standard: Rs. 1,00,000.00
    # 2. INR 500
    # 3. 500 INR
    # 4. Rs.500
    
    patterns = [
        # Rs/INR prefix with optional dots/colons and spaces, then amount
        r'(?:rs\.?|inr\.?)\s*[:\-]?\s*([0-9,]+\.?\d*)',

        # Amount following "with" or "of" (e.g. "debited with 1890.00")
        # Require decimals to be more specific if no currency keyword is present
        r'(?:\bwith\b|\bof\b)\s*([0-9,]+\.\d{2})\b',
        
        # Amount then INR/Rs
        r'([0-9,]+\.?\d*)\s*[:\-]?\s*(?:rs\.?|inr\.?)',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text_lower)
        if match:
            amount_str = match.group(1)
            # Remove commas
            clean_str = amount_str.replace(',', '')
            try:
                return float(clean_str)
            except ValueError:
                continue
                
    return None

def clean_description(text: str) -> str:
    """
    Clean transaction description by removing common prefixes and technical info.
    
    Args:
        text: Original SMS text
        
    Returns:
        Cleaned description string
    """
    # 1. Remove "Ref:", "Txn Id:", "Info:"
    # regex to remove "Ref: 12345" or "Txn: 12345"
    text = re.sub(r'(?:ref|txn|info|bus end|val)\s*[:\-]?\s*[a-zA-Z0-9]+', '', text, flags=re.IGNORECASE)
    
    # 2. Remove "Avl Bal: ..."
    text = re.sub(r'(?:avl|clear|eff)\s*bal\s*[:\-]?\s*(?:rs\.?|inr)?\s*[0-9,.]+', '', text, flags=re.IGNORECASE)
    
    # 3. Remove Account Number "A/C XXXX1234"
    text = re.sub(r'(?:a/c|acct|account)\s*(?:no\.?)?\s*[x*0-9]+', '', text, flags=re.IGNORECASE)
    
    # 4. Remove boilerplate "Your a/c has been..."
    text = re.sub(r'your\s+(?:a/c|account)\s+has\s+been\s+(?:debited|credited)', '', text, flags=re.IGNORECASE)
    
    # 5. Remove currency amounts (since we extracted them)
    text = re.sub(r'(?:rs\.?|inr)\s*[0-9,.]+', '', text, flags=re.IGNORECASE)
    
    # 6. Remove "debited", "credited"
    text = re.sub(r'\b(?:debited|credited|withdrawn|deposited)\b', '', text, flags=re.IGNORECASE)
    
    # 7. Remove "to", "from" if at start/end
    text = re.sub(r'^\s*(?:to|from)\s+', '', text, flags=re.IGNORECASE)
    
    # Cleanup whitespace
    text = re.sub(r'\s+', ' ', text).strip()
    
    return text

def test_amount_extraction():
    test_cases = [
        ("Rs 1,00,000.00 debited", 100000.0),
        ("INR 500.50 credited", 500.5),
        ("Txn of Rs. 450 done", 450.0),
        ("Paid 500 INR to merchant", 500.0),
        ("No amount here", None)
    ]
    
    print("Testing Amount Extraction")
    print("-" * 50)
    for txt, expected in test_cases:
        res = extract_amount(txt)
        match = "✅" if res == expected else f"❌ Got {res}"
        print(f"'{txt}' -> Expected: {expected} | {match}")

if __name__ == "__main__":
    test_amount_extraction()
