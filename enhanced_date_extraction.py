"""
Enhanced Date Extraction Module
Extracts transaction dates from SMS text with support for various formats and relative dates.
"""

import re
from datetime import datetime, timedelta
from typing import Optional, Union, List

class DateExtractor:
    """
    Extracts transaction dates from SMS text.
    Uses message timestamp as reference for relative dates / incomplete years.
    """
    
    def __init__(self):
        # Compiled patterns for performance
        # We use regex to find potential date strings first
        self.date_patterns = [
            # DD-MM-YYYY or DD/MM/YYYY or DD.MM.YYYY
            (r'\b(\d{1,2}[-/.]\d{1,2}[-/.](?:20)?\d{2})\b', 'numeric_full'),
            
            # DD-Mon-YYYY or DD Mon YYYY (e.g., 12-Jan-2023, 12 Jan 2023)
            (r'\b(\d{1,2}[-/\s]*(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[-/\s,.]*(?:20)?\d{2,4})\b', 'text_full'),
            
            # DD-Mon (Year inferred)
            (r'\b(\d{1,2}[-/\s]*(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*)\b', 'text_partial'),
            
            # YYYY-MM-DD (ISO)
            (r'\b((?:20)?\d{2}[-/.]\d{1,2}[-/.]\d{1,2})\b', 'iso')
        ]
        
    def _parse_date_string(self, date_str: str, fmt_type: str, ref_dt: datetime) -> Optional[datetime]:
        """Helper to parse date string based on format type"""
        date_str = date_str.strip()
        
        try:
            # Handle numeric formats
            if fmt_type == 'numeric_full':
                # Try common separators
                for sep in ['-', '/', '.']:
                    if sep in date_str:
                        parts = date_str.split(sep)
                        if len(parts) == 3:
                            d, m, y = parts
                            if len(y) == 2: y = '20' + y
                            return datetime(int(y), int(m), int(d))
                            
            # Handle text formats
            elif 'text' in fmt_type:
                # Normalize separators to space
                clean_str = re.sub(r'[-/.,]', ' ', date_str)
                parts = clean_str.split()
                
                if len(parts) >= 2:
                    d = parts[0]
                    mon = parts[1][:3].title() # Jan, Feb...
                    y = str(ref_dt.year)
                    
                    if len(parts) >= 3:
                        y = parts[2]
                        if len(y) == 2: y = '20' + y
                    
                    # Map month name to number
                    months = {'Jan': 1, 'Feb': 2, 'Mar': 3, 'Apr': 4, 'May': 5, 'Jun': 6,
                              'Jul': 7, 'Aug': 8, 'Sep': 9, 'Oct': 10, 'Nov': 11, 'Dec': 12}
                    
                    if mon in months:
                        dt = datetime(int(y), months[mon], int(d))
                        
                        # Handle future date logic for partial dates (DD-Mon)
                        # If parsed date is in future relative to ref_dt (with buffer), assumes previous year
                        if fmt_type == 'text_partial':
                             if dt > ref_dt + timedelta(days=5): # 5 days buffer
                                 dt = dt.replace(year=dt.year - 1)
                        return dt

            # Handle ISO
            elif fmt_type == 'iso':
                 # YYYY-MM-DD
                 for sep in ['-', '/', '.']:
                    if sep in date_str:
                         parts = date_str.split(sep)
                         if len(parts) == 3:
                             y, m, d = parts
                             if len(y) == 2: y = '20' + y
                             return datetime(int(y), int(m), int(d))
                             
        except Exception:
            return None
            
        return None

    def extract_date(self, text: str, reference_date: Optional[Union[datetime, str]] = None) -> Optional[datetime]:
        """
        Extract date from text.
        
        Args:
            text: SMS message text
            reference_date: Timestamp of the message (datetime or string description)
            
        Returns:
            Extracted date as datetime object or None if not found
        """
        if not text:
            return None
            
        text_clean = str(text).strip()
        
        # Parse reference date
        ref_dt = datetime.now()
        if reference_date:
            if isinstance(reference_date, datetime):
                ref_dt = reference_date
            elif isinstance(reference_date, str):
                try:
                    # Basic string parsing if needed, but usually passed as datetime
                    pass 
                except:
                    pass

        # 1. Check relative keywords (Highest Priority)
        lower_text = text_clean.lower()
        if 'today' in lower_text:
            return ref_dt
            
        if 'yesterday' in lower_text or "y'day" in lower_text:
            return ref_dt - timedelta(days=1)
            
        # 2. explicit patterns
        for pattern, fmt_type in self.date_patterns:
            match = re.search(pattern, text_clean, re.IGNORECASE)
            if match:
                date_str = match.group(1)
                parsed_date = self._parse_date_string(date_str, fmt_type, ref_dt)
                if parsed_date:
                    return parsed_date
                    
        return None

def test_extractor():
    """Test standard cases"""
    extractor = DateExtractor()
    ref = datetime(2025, 2, 11) # Feb 11, 2025
    
    cases = [
        ("Txn of Rs 500 on 12-01-25 done", datetime(2025, 1, 12)),
        ("Paid 100 on 10/02/2025", datetime(2025, 2, 10)),
        ("Bill for 15-Jan paid", datetime(2025, 1, 15)), # Year inference
        ("Received today", ref),
        ("Sent yesterday", ref - timedelta(days=1)),
        ("On 05 Feb 25 debited", datetime(2025, 2, 5)),
        ("Statement for Jan 25 generated", datetime(2025, 1, 25)), # Ambiguous? "Jan 25" -> Jan 25th or Jan 2025? Dateparser handles this well usually
    ]
    
    print(f"Reference Date: {ref.strftime('%Y-%m-%d')}")
    print("-" * 60)
    for txt, expected in cases:
        result = extractor.extract_date(txt, ref)
        match = "✅" if result and result.date() == expected.date() else f"❌ Got {result}"
        print(f"'{txt}' -> Expected: {expected.strftime('%Y-%m-%d')} | {match}")

if __name__ == "__main__":
    test_extractor()
