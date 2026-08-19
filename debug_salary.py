"""Debug: see all real credits that pass the bank_txn filter"""
import csv, re, datetime, sys
sys.path.insert(0, '.')
from test_sms_features import classify_sms

fname = 'sqllab_untitled_query_5_20260626T114324.csv'
rows = []
with open(fname, encoding='utf-8') as f:
    for row in csv.DictReader(f):
        cleaned = {k.lstrip('\ufeff'): v for k, v in row.items()}
        rows.append(cleaned)

# Dedup
seen = set()
unique = []
for row in rows:
    body = row.get('body_text', '')
    ts = row.get('received_at', '')[:16]
    key = (body, ts)
    if key not in seen:
        seen.add(key)
        unique.append(row)

bank_txn_pattern = re.compile(
    r'(?:a/?c|acct?|account)\s*(?:no\.?\s*)?(?:XX|xx|\*{2,3})\w+|'
    r'\bUPI\s*(?:Ref|:)|NEFT|IMPS|RTGS|UTR\s*\w+|'
    r'\bavl\.?bal|avail\.?\s*bal|total\s*(?:avail|bal)',
    re.IGNORECASE
)

# Get real credits > 10K
print("=== REAL BANK CREDITS > 10K (with account/UPI/NEFT ref) ===\n")
for row in unique:
    body = row.get('body_text', '')
    f = classify_sms(body)
    ts = row.get('received_at', '')
    
    if (f['is_credit'] and f.get('amount') and f['amount'] > 10000
        and f['has_txn'] and not f['has_promo'] and not f.get('has_emi') and not f.get('has_cc')
        and bank_txn_pattern.search(body)):
        
        try:
            if 'T' in ts:
                dt = datetime.datetime.fromisoformat(ts.replace('Z', '+00:00'))
            else:
                dt = datetime.datetime.strptime(ts[:10], '%Y-%m-%d')
            day = dt.day
            month = f"{dt.year}-{dt.month:02d}"
        except:
            day = '?'
            month = '?'
        
        print(f"Rs.{f['amount']:>10,.0f} | day={day:>2} | {month} | {body[:100]}")

print("\n\n=== ALSO CHECK: Rs.13K and Rs.40K credits specifically ===\n")
for row in unique:
    body = row.get('body_text', '')
    f = classify_sms(body)
    if f.get('amount') and 12000 <= f['amount'] <= 14000 and f['is_credit']:
        has_bank = bool(bank_txn_pattern.search(body))
        print(f"Rs.{f['amount']:>8,.0f} bank={has_bank} txn={f['has_txn']} promo={f['has_promo']} | {body[:100]}")
    if f.get('amount') and 38000 <= f['amount'] <= 42000 and f['is_credit']:
        has_bank = bool(bank_txn_pattern.search(body))
        print(f"Rs.{f['amount']:>8,.0f} bank={has_bank} txn={f['has_txn']} promo={f['has_promo']} | {body[:100]}")
