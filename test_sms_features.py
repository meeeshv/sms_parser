"""
SMS Financial Feature Detection — Local Test Script
=====================================================
Tests ONLY the NEW features we're adding to the pipeline:
  - Salary / Income / Profession
  - EMI / Loan detection
  - Credit Card detection
  - Investment detection
  - Stress signals (bounce, low balance)

Account detection and balance extraction are ALREADY WORKING
in run_bq_pipeline.py — we don't touch those.

Usage:
    python test_sms_features.py <csv_file>
    python test_sms_features.py  (runs on all sqllab_*.csv files in current dir)
"""

import re
import csv
import sys
import os
import glob
from collections import defaultdict
from datetime import datetime

# ============================================================
# REGEX PATTERNS — Same ones that will go into BigQuery SQL
# ============================================================

# Existing pipeline patterns (only used for classification context)
TRANSACTION_PATTERN = re.compile(
    r'debited|credited|withdrawn|deposited|transferred|debit|credit|'
    r'withdrawal|deposit|transfer|\bpaid\b|\breceived\b|\bsent\b|'
    r'\btransaction\b|\btxn\b|\bdr\b|\bcr\b|\bdr\.\b|\bcr\.\b|'
    r'payment|spent|purchase|refund|reversed',
    re.IGNORECASE
)

DEBIT_PATTERN = re.compile(r'debited|\bdebit\b|\bdr\b|withdrawn', re.IGNORECASE)
CREDIT_PATTERN = re.compile(r'credited|\bcredit\b(?!\s*card)|\bcr\b|deposited|\breceived\b|refund', re.IGNORECASE)

PROMOTIONAL_PATTERN = re.compile(
    r'\boffer\b|click\s+here|apply\s+now|cashback|\brewards\b|'
    r'\bdiscount\b|\bsale\b|upgrade|exclusive|pre-approved|\beligible\b',
    re.IGNORECASE
)

AMOUNT_PATTERN = re.compile(r'(?:Rs\.?|INR)\s*([\d,]+\.?\d*)', re.IGNORECASE)

# ============================================================
# NEW FEATURE PATTERNS — These are what we're testing
# ============================================================

# 1. SALARY / INCOME
SALARY_PATTERN = re.compile(
    r'salary.*(?:credited|deposited|received|cr\b)|'
    r'(?:credited|deposited|received).*salary|'
    r'\bsal[\.\s]*cr\b|\bsal[\.\s]*credit\b|'
    r'\bpayroll\b.*(?:credit|deposit)|'
    r'(?:credit|deposit).*\bpayroll\b|'
    r'\bwages?\b.*(?:credit|deposit|paid)|'
    r'\bstipend\b.*(?:credit|deposit)',
    re.IGNORECASE
)
SALARY_NEGATIVE_PATTERN = re.compile(
    r'salary.*not\s*credited|no\s*salary\s*credit|'
    r'salary\s*a/?c\s*(?:is\s*)?active|salary\s*a/?c\s*details|'
    r'inform.*payroll|update.*salary|verify\s*salary|'
    r'leverage.*salary|potential.*salary',
    re.IGNORECASE
)

# 2. EMI / LOAN
EMI_PATTERN = re.compile(
    r'\bemi\b|nach.*debit|nach.*dr|auto[\s\-]*debit|'
    r'loan.*(?:debit|payment|instalment|installment|repayment)|'
    r'(?:debit|payment).*loan|\binstalment\b|\binstallment\b|'
    r'loan\s*(?:a/?c|account)|'
    r'(?:home|personal|car|vehicle|education|gold)\s*loan',
    re.IGNORECASE
)

# 3. CREDIT CARD
CREDIT_CARD_PATTERN = re.compile(
    r'credit\s*card|card\s*statement|'
    r'total\s*(?:amount\s*)?due|minimum\s*(?:amount\s*)?due|'
    r'(?:visa|mastercard|rupay)\s*card|'
    r'credit.*card.*(?:used|swipe|spent|purchase|ending)|'
    r'\bcc\s*bill\b|\bcard\s*bill\b|\bcc\s*payment\b',
    re.IGNORECASE
)
CREDIT_CARD_NEGATIVE_PATTERN = re.compile(r'debit\s*card|atm\s*card', re.IGNORECASE)

# 4. INVESTMENT / SAVINGS
# NOTE: Platform names alone are too broad (catches OTPs, promos)
# Require transaction/statement context for platform names
INVESTMENT_PATTERN = re.compile(
    r'mutual\s*fund|'
    r'\bmf\b.*(?:purchase|redeem|switch|invest)|'
    r'(?:zerodha|groww|upstox|angel\s*(?:one|broking)).*(?:reported|fund\s*bal|securities|purchase|redeem|statement|account|folio)|'
    r'(?:reported|fund\s*bal|securities|purchase|redeem|statement|folio).*(?:zerodha|groww|upstox|angel\s*(?:one|broking))|'
    r'kite\s*(?:by|app)|\bnav\b.*(?:fund|units?)|(?:fund|units?).*\bnav\b|'
    r'\bfolio\b.*(?:purchase|redeem|units)|'
    r'(?:fixed|fd)\s*deposit|(?:recurring|rd)\s*deposit|'
    r'\bppf\b|\bnps\b|\bipo\b.*(?:apply|allot|refund)|'
    r'(?:(?:life|health|term)\s*)?insurance\s*(?:premium|policy)|'
    r'(?:premium|policy).*(?:life|health|term)\s*insurance|'
    r'\blic\b.*(?:premium|policy)|(?:premium|policy).*\blic\b',
    re.IGNORECASE
)
# Negative pattern: exclude railway ticket insurance, OTPs, promos
INVESTMENT_NEGATIVE_PATTERN = re.compile(
    r'\bpnr\b|\botp\b|one\s*time\s*password|\bverification\b|'
    r'complete\s*your.*(?:account|process|kyc)|'
    r'waiting\s*to\s*welcome|download\s*(?:the\s*)?app',
    re.IGNORECASE
)
# Separate SIP pattern — checked on ALL SMS (not just investment)
# SIP OTPs (cancel/modify SIP) still indicate user has SIP
SIP_PATTERN = re.compile(
    r'\bsip\b(?!\s*(?:trunk|call))',
    re.IGNORECASE
)

# 5. BOUNCE / PAYMENT FAILURE
BOUNCE_PATTERN = re.compile(
    r'insufficient\s*fund|insufficient\s*bal|'
    r'nach.*(?:return|reject|unpaid|dishonour)ed?|'
    r'(?:return|reject|unpaid|dishonour)ed?.*nach|'
    r'\bbounce[d]?\b|\bdishonour(?:ed)?\b|'
    r'payment\s*(?:returned|rejected|failed)|'
    r'(?:debit|emi|auto).*failed|'
    r'(?:txn|transaction).*(?:failed|declined)|'
    r'unable\s*to\s*(?:debit|process)',
    re.IGNORECASE
)
BOUNCE_NEGATIVE_PATTERN = re.compile(
    r'(?:will|shall)\s*be\s*due|please\s*maintain\s*sufficient|'
    r'ensure\s*(?:a\s*)?sufficient|maintain\s*sufficient|'
    r'(?:will|shall)\s*be\s*(?:deducted|debited)|'
    r'upcoming\s*(?:emi|payment|instalment)',
    re.IGNORECASE
)

# 6. LOW BALANCE / STRESS
LOW_BALANCE_PATTERN = re.compile(
    r'balance\s*(?:is\s*)?(?:low|below|less\s*than)|'
    r'(?:low|insufficient)\s*balance|'
    r'below\s*(?:minimum|required)\s*(?:balance|amount)|'
    r'\boverdue\b.*(?:emi|loan|payment)|'
    r'(?:emi|loan|payment).*\boverdue\b|'
    r'penalty.*(?:late\s*payment|non.?payment|delay)|'
    r'(?:late\s*payment|non.?payment|delay).*(?:penalty|charge|fee)',
    re.IGNORECASE
)

# 7. GIG PLATFORM (delivery/ride gig workers)
GIG_PLATFORM_PATTERN = re.compile(
    r'\bswiggy\b|\bzomato\b|\bola\b|\buber\b|\bdunzo\b|'
    r'\brapido\b|\burban\s*company\b|\bporter\b|\bbigbasket\b|'
    r'\bblinkit\b|\binstamart\b|\bzepto\b|'
    r'\bflipkart\s*seller\b|\bamazon\s*seller\b|\bmeesho\b',
    re.IGNORECASE
)

# 8. BUSINESS KEYWORDS (GST, invoice, business transactions)
# NOTE: GST alone is too broad (matches phone bills, restaurant receipts)
# Require GST/invoice to appear with payment/business context
BUSINESS_KEYWORD_PATTERN = re.compile(
    r'\bgst\s*(?:payment|return|filing|challan|credit|input|output|liability)\b|'
    r'\bgstin\b|\bbulk\s*transfer\b|'
    r'\bcurrent\s*a/?c\b.*(?:credited|debited|balance)|'
    r'(?:credited|debited|balance).*\bcurrent\s*a/?c\b|'
    r'\btrade\s*credit\b|\bvendor\s*payment\b|\bsupplier\s*payment\b|'
    r'\bmerchant\s*settlement\b|\bsettlement\s*credit\b|'
    r'\bpayout\b.*(?:credited|processed)',
    re.IGNORECASE
)

# 9. EPFO / PROVIDENT FUND (strongest salaried signal)
EPFO_PATTERN = re.compile(
    r'\bepfo\b|\bepf\b|\bprovident\s*fund\b|\bpf\s*(?:contribution|credited|deposited|received)\b|'
    r'\buan\b.*(?:\d{12})|\bpf\s*a/?c\b|\bemployer.*(?:pf|provident)|'
    r'\bpf\s*balance\b|\bpassbook.*(?:epf|pf)|(?:epf|pf).*passbook|'
    r'\btds\b.*\bsalary\b|\bform\s*16\b|\bform\s*26as\b',
    re.IGNORECASE
)


# FEATURE DETECTION
# ============================================================

def extract_amount(body_text):
    """Extract monetary amount from SMS"""
    match = AMOUNT_PATTERN.search(body_text)
    if match:
        try:
            return float(match.group(1).replace(',', ''))
        except ValueError:
            return None
    return None


def classify_sms(body_text):
    """Classify a single SMS and return its features"""
    body_lower = body_text.lower()
    has_url = bool(re.search(r'https?://|www\.', body_text))
    is_debit = bool(DEBIT_PATTERN.search(body_lower))
    is_credit = bool(CREDIT_PATTERN.search(body_lower))
    has_promo = bool(PROMOTIONAL_PATTERN.search(body_lower))
    has_txn = bool(TRANSACTION_PATTERN.search(body_lower))

    # Apply positive + negative patterns
    has_salary = bool(SALARY_PATTERN.search(body_lower)) and not bool(SALARY_NEGATIVE_PATTERN.search(body_lower))
    has_cc = bool(CREDIT_CARD_PATTERN.search(body_lower)) and not bool(CREDIT_CARD_NEGATIVE_PATTERN.search(body_lower))
    has_bounce = bool(BOUNCE_PATTERN.search(body_lower)) and not bool(BOUNCE_NEGATIVE_PATTERN.search(body_lower))
    has_emi = bool(EMI_PATTERN.search(body_lower)) and not (has_promo and has_url and not has_txn)
    has_investment = bool(INVESTMENT_PATTERN.search(body_lower)) and not bool(INVESTMENT_NEGATIVE_PATTERN.search(body_lower))
    has_sip_keyword = bool(SIP_PATTERN.search(body_lower))
    has_low_bal = bool(LOW_BALANCE_PATTERN.search(body_lower))
    has_gig = bool(GIG_PLATFORM_PATTERN.search(body_lower))
    has_biz = bool(BUSINESS_KEYWORD_PATTERN.search(body_lower))
    has_pf = bool(EPFO_PATTERN.search(body_lower))

    amount = extract_amount(body_text)

    # Classify type
    if has_bounce:
        sms_type = 'BOUNCE'
    elif has_low_bal and not has_txn:
        sms_type = 'LOW_BALANCE_ALERT'
    elif has_salary and is_credit:
        sms_type = 'SALARY_CREDIT'
    elif has_emi and has_txn and is_debit:
        sms_type = 'EMI_PAYMENT'
    elif has_cc and has_txn:
        sms_type = 'CREDIT_CARD_TXN'
    elif has_investment:
        sms_type = 'INVESTMENT'
    elif has_emi and has_promo:
        sms_type = 'LOAN_PROMO'
    elif has_cc and has_promo:
        sms_type = 'CC_PROMO'
    else:
        sms_type = None  # Not a new feature — skip

    return {
        'sms_type': sms_type,
        'has_salary': has_salary,
        'has_emi': has_emi,
        'has_cc': has_cc,
        'has_investment': has_investment,
        'has_sip_keyword': has_sip_keyword,
        'has_bounce': has_bounce,
        'has_low_bal': has_low_bal,
        'has_gig': has_gig,
        'has_biz': has_biz,
        'has_pf': has_pf,
        'is_debit': is_debit,
        'is_credit': is_credit,
        'has_promo': has_promo,
        'has_txn': has_txn,
        'amount': amount,
    }


# ============================================================
# PROFESSION CLASSIFICATION
# ============================================================

def classify_profession(features_list):
    """
    Multi-signal scoring system for profession classification.
    Each signal adds points to one or more professions.
    Highest score wins.
    """
    scores = {
        'salaried': 0,
        'business_owner': 0,
        'small_business': 0,
        'daily_wage': 0,
        'gig_worker': 0,
        'freelancer': 0,
    }
    signals = []  # Track which signals fired (for debugging)

    # --- Extract data ---
    credit_sms = [f for f in features_list if f['is_credit'] and f.get('amount')]
    debit_sms = [f for f in features_list if f['is_debit'] and f.get('amount')]
    all_txn = [f for f in features_list if f['has_txn']]
    salary_credits = [f for f in features_list if f['has_salary'] and f['is_credit'] and f.get('amount', 0) and f['amount'] > 5000]
    small_credits = [f for f in credit_sms if f['amount'] < 1000]
    medium_credits = [f for f in credit_sms if 1000 <= f['amount'] <= 100000]
    large_credits = [f for f in credit_sms if f['amount'] > 100000]
    # GIG: only count CREDITS from gig platforms (earning), not DEBITS (ordering food)
    # Also exclude REFUNDS — "your Blinkit refund credited" is not gig income
    refund_pattern = re.compile(r'refund|refunded|initiated.*refund', re.IGNORECASE)
    gig_credits = [f for f in features_list if f.get('has_gig') and f['is_credit'] 
                   and not refund_pattern.search(f.get('body_text', ''))]
    gig_all = [f for f in features_list if f.get('has_gig')]
    biz_sms = [f for f in features_list if f.get('has_biz')]
    pf_sms = [f for f in features_list if f.get('has_pf')]

    # --- SIGNAL 1: EPFO / PF (strongest salaried signal) ---
    if pf_sms:
        scores['salaried'] += 15
        signals.append(f'EPFO/PF_detected({len(pf_sms)} SMS)')

    # --- SIGNAL 2: Salary keyword ---
    if salary_credits:
        scores['salaried'] += 10
        signals.append(f'salary_keyword({len(salary_credits)} SMS)')

    # --- SIGNAL 3: Recurring same-amount credits (salary pattern) ---
    if credit_sms:
        amounts = [round(f['amount'], -2) for f in credit_sms if f['amount'] > 5000]  # Round to nearest 100
        from collections import Counter
        amount_freq = Counter(amounts)
        most_common_amt, most_common_count = amount_freq.most_common(1)[0] if amount_freq else (0, 0)
        if most_common_count >= 3 and most_common_amt >= 10000:
            # 3+ recurring credits of same amount >= 10K = strong salary signal
            scores['salaried'] += 10
            signals.append(f'recurring_credit_strong(Rs.{most_common_amt:,.0f} x{most_common_count})')
        elif most_common_count >= 2 and most_common_amt >= 10000:
            scores['salaried'] += 5
            signals.append(f'recurring_credit(Rs.{most_common_amt:,.0f} x{most_common_count})')

    # --- SIGNAL 4: Large credits > 1L ---
    # KEY: If recurring credits exist, large credits are likely salary, not business
    has_recurring = most_common_count >= 2 and most_common_amt >= 10000
    if len(large_credits) >= 10 and not has_recurring:
        # Many large credits WITHOUT recurring pattern = likely business
        scores['business_owner'] += 10
        signals.append(f'many_large_credits_1L+({len(large_credits)} times, no recurring)')
    elif len(large_credits) >= 10 and has_recurring:
        # Many large credits WITH recurring = high-salaried person
        scores['salaried'] += 5
        scores['business_owner'] += 3
        signals.append(f'large_credits_1L+({len(large_credits)} times, BUT recurring exists → likely salary)')
    elif len(large_credits) >= 2:
        scores['business_owner'] += 3
        if has_recurring:
            scores['salaried'] += 3
        signals.append(f'large_credits_1L+({len(large_credits)} times)')
    elif len(large_credits) == 1:
        scores['business_owner'] += 2
        signals.append(f'large_credit_1L+(1 time)')

    # --- SIGNAL 5: Business keywords (GST, invoice, etc.) ---
    if len(biz_sms) >= 3:
        scores['business_owner'] += 7
        scores['small_business'] += 5
        signals.append(f'biz_keywords({len(biz_sms)} SMS)')
    elif len(biz_sms) >= 1:
        scores['business_owner'] += 3
        scores['small_business'] += 3
        signals.append(f'biz_keyword({len(biz_sms)} SMS)')

    # --- SIGNAL 6: High transaction volume ---
    # Reduced weight — salaried people with UPI also have high volume
    if len(all_txn) > 200:
        scores['business_owner'] += 3
        scores['small_business'] += 2
        signals.append(f'high_txn_volume({len(all_txn)} txns)')

    # --- SIGNAL 7: Many small credits < 1K (daily wage pattern) ---
    if len(small_credits) > 30:
        scores['daily_wage'] += 10
        signals.append(f'many_small_credits({len(small_credits)})')
    elif len(small_credits) > 15:
        scores['daily_wage'] += 7
        signals.append(f'small_credits({len(small_credits)})')

    # --- SIGNAL 8: Gig platform CREDITS (earning from gig work) ---
    if len(gig_credits) >= 5:
        scores['gig_worker'] += 10
        signals.append(f'gig_credits({len(gig_credits)} credit SMS from platforms)')
    elif len(gig_credits) >= 1:
        scores['gig_worker'] += 5
        signals.append(f'gig_credits({len(gig_credits)} credit SMS from platforms)')
    # Note: gig DEBITS (ordering food) don't count — that's just being a customer
    gig_debits = len(gig_all) - len(gig_credits)
    if gig_debits > 0 and not gig_credits:
        signals.append(f'gig_debits_only({gig_debits} orders, NOT a gig worker)')

    # --- SIGNAL 9: Regular medium credits (small business) ---
    if len(medium_credits) >= 10:
        scores['small_business'] += 5
        signals.append(f'medium_credits({len(medium_credits)})')
    elif len(medium_credits) >= 5:
        scores['small_business'] += 3
        scores['freelancer'] += 2
        signals.append(f'some_medium_credits({len(medium_credits)})')

    # --- SIGNAL 10: Few irregular credits (freelancer) ---
    if 1 <= len(credit_sms) <= 10 and not salary_credits and not gig_credits:
        scores['freelancer'] += 5
        signals.append(f'few_irregular_credits({len(credit_sms)})')

    # --- Determine winner ---
    max_score = max(scores.values())
    if max_score == 0:
        if len(credit_sms) >= 1:
            return ['irregular_income'], scores, signals
        return ['no_income_data'], scores, signals

    # Return ALL professions that tied at max score
    winners = [prof for prof, score in scores.items() if score == max_score]
    return winners, scores, signals


# ============================================================
# MAIN PROCESSING
# ============================================================

def process_file(filename):
    """Process a CSV and show new feature detection results"""
    # Read CSV
    rows = []
    with open(filename, encoding='utf-8') as f:
        for row in csv.DictReader(f):
            cleaned = {k.lstrip('\ufeff'): v for k, v in row.items()}
            rows.append(cleaned)

    # Deduplicate SMS
    seen = set()
    unique = []
    for row in rows:
        body = row.get('body_text', '')
        ts = row.get('received_at', '')[:16]
        key = (body, ts)
        if key not in seen:
            seen.add(key)
            unique.append(row)

    dedup_count = len(rows) - len(unique)

    # Classify each SMS
    features_list = []
    for row in unique:
        f = classify_sms(row.get('body_text', ''))
        f['body_text'] = row.get('body_text', '')
        f['received_at'] = row.get('received_at', '')
        features_list.append(f)

    # Group detections by type
    by_type = defaultdict(list)
    for f in features_list:
        if f['sms_type']:
            by_type[f['sms_type']].append(f)

    # Get user ID
    user_id = unique[0].get('user_id', 'unknown') if unique else 'unknown'

    # Profession
    professions, scores, signals = classify_profession(features_list)
    prof_display = ' / '.join(p.upper() for p in professions)
    is_tie = len(professions) > 1

    # Salary details
    salary_sms = by_type.get('SALARY_CREDIT', [])
    latest_salary = salary_sms[0]['amount'] if salary_sms and salary_sms[0]['amount'] else None

    # EMI (only real debits)
    emi_real = [f for f in by_type.get('EMI_PAYMENT', []) if f['amount']]
    emi_amounts = set(round(f['amount'], 0) for f in emi_real)  # Unique EMI amounts

    # Credit card
    cc_real = [f for f in by_type.get('CREDIT_CARD_TXN', []) if f['amount']]

    # Investment / SIP
    inv_all = by_type.get('INVESTMENT', [])
    # SIP: check ALL SMS (not just investment) — SIP OTPs count too
    sip_sms = [f for f in features_list if f.get('has_sip_keyword')]

    # Stress
    bounce_sms = by_type.get('BOUNCE', [])
    low_bal_sms = by_type.get('LOW_BALANCE_ALERT', [])

    # ============================================================
    # PRINT RESULTS
    # ============================================================
    print(f"\n{'='*70}")
    print(f"  NEW FEATURES TEST — User: {user_id}")
    print(f"  Raw SMS: {len(rows)} | Deduped: {dedup_count} | Analyzed: {len(unique)}")
    print(f"{'='*70}")

    print(f"\n  1. PROFESSION / INCOME")
    if is_tie:
        print(f"     Result:  >>> TIE: {prof_display} <<<")
    else:
        print(f"     Result:  >>> {prof_display} <<<")
    print(f"     Salary SMS found:       {len(salary_sms)}")
    print(f"     Latest salary amount:   {'Rs.' + f'{latest_salary:,.0f}' if latest_salary else 'N/A'}")
    print(f"")
    print(f"     SCORING BREAKDOWN:")
    for prof, score in sorted(scores.items(), key=lambda x: -x[1]):
        bar = '█' * score
        marker = ' ◄── TIED' if prof in professions and is_tie and score > 0 else (' ◄── WINNER' if prof in professions and score > 0 else '')
        print(f"       {prof:18s}  {score:3d}  {bar}{marker}")
    print(f"")
    print(f"     SIGNALS FIRED:")
    for sig in signals:
        print(f"       • {sig}")

    print(f"\n  2. EMI / LOANS")
    print(f"     Real EMI payments:      {len(emi_real)}")
    print(f"     Unique EMI amounts:     {', '.join(f'Rs.{a:,.0f}' for a in sorted(emi_amounts)) if emi_amounts else 'None'}")
    print(f"     Loan promos (excluded): {len(by_type.get('LOAN_PROMO', []))}")

    print(f"\n  3. CREDIT CARD")
    print(f"     CC transactions:        {len(cc_real)}")
    print(f"     CC promos (excluded):   {len(by_type.get('CC_PROMO', []))}")

    sip_with_amt = [s for s in sip_sms if s.get('amount')]
    if sip_sms:
        sip_display = f'YES ({len(sip_sms)} SMS)'
        if sip_with_amt:
            sip_display += f' - Rs.{sip_with_amt[0]["amount"]:,.0f}/purchase'
    else:
        sip_display = 'No'

    print(f"\n  4. INVESTMENTS")
    print(f"     Investment SMS:         {len(inv_all)}")
    print(f"     SIP detected:           {sip_display}")

    # --- Income / Spend / EMI estimation ---
    import datetime

    # Parse dates for all features
    for f in features_list:
        ts = f.get('received_at', '') or ''
        f['_date'] = None
        if ts:
            try:
                if 'T' in ts:
                    f['_date'] = datetime.datetime.fromisoformat(ts.replace('Z', '+00:00'))
                else:
                    f['_date'] = datetime.datetime.strptime(ts[:10], '%Y-%m-%d')
            except:
                pass

    # === SALARY DETECTION ===
    # Step 1: Only REAL bank credit transactions
    # Must have: account number (XX/xx/***) OR UPI/NEFT/IMPS ref
    # This filters out: loan promos ("Freo Credit awaits"), CC promos, etc.
    bank_txn_pattern = re.compile(
        r'(?:a/?c|acct?|account)\s*(?:no\.?\s*)?(?:XX|xx|\*{2,3})\w+|'  # account number like XX3302, ***6356
        r'\bUPI\s*(?:Ref|:)|NEFT|IMPS|RTGS|UTR\s*\w+|'                  # transaction reference
        r'\bavl\.?bal|avail\.?\s*bal|total\s*(?:avail|bal)',              # available balance mentioned
        re.IGNORECASE
    )
    real_credits = [f for f in features_list
                    if f['is_credit'] and f.get('amount') and f['amount'] > 3000
                    and f['has_txn']                                    # has transaction keyword
                    and not f['has_promo']                              # NOT a promo
                    and not f.get('has_emi')                            # NOT EMI related
                    and not f.get('has_cc')                             # NOT credit card
                    and f.get('_date')                                  # has valid date
                    and bank_txn_pattern.search(f.get('body_text',''))] # MUST be real bank SMS

    # Step 2: Group by approximate amount (±10% tolerance)
    salary_candidates = []
    used = set()
    sorted_credits = sorted(real_credits, key=lambda x: x['amount'])

    for i, cr in enumerate(sorted_credits):
        if i in used:
            continue
        group = [cr]
        used.add(i)
        for j in range(i + 1, len(sorted_credits)):
            if j in used:
                continue
            if abs(sorted_credits[j]['amount'] - cr['amount']) / cr['amount'] <= 0.10:
                group.append(sorted_credits[j])
                used.add(j)

        if len(group) >= 3:
            # Step 3: Check day-of-month consistency
            days = [g['_date'].day for g in group]
            months = set(f"{g['_date'].year}-{g['_date'].month:02d}" for g in group)
            avg_day = sum(days) / len(days)
            # Day spread: how consistent is the day of month?
            day_deviations = [abs(d - avg_day) for d in days]
            avg_deviation = sum(day_deviations) / len(day_deviations)

            avg_amount = sum(g['amount'] for g in group) / len(group)

            salary_candidates.append({
                'amount': round(avg_amount),
                'count': len(group),
                'months': len(months),
                'avg_day': round(avg_day),
                'day_deviation': round(avg_deviation, 1),
                'days': sorted(days),
                'sample': group[0].get('body_text', '')[:100],
                # Score: tight day pattern + higher amount + more months = better salary
                'is_tight': avg_deviation <= 5,
                'score': (100 if avg_deviation <= 3 else (50 if avg_deviation <= 5 else 0))
                         + len(months) * 5
                         + min(avg_amount / 1000, 50)  # favor higher amounts, capped
            })

    # Step 4: Pick best salary — must have tight day pattern, then highest score
    # Filter to only tight patterns first
    tight_candidates = [c for c in salary_candidates if c['is_tight']]
    if tight_candidates:
        tight_candidates.sort(key=lambda x: -x['score'])
        best_salary = tight_candidates[0]
    elif salary_candidates:
        salary_candidates.sort(key=lambda x: -x['score'])
        best_salary = salary_candidates[0]
    else:
        best_salary = None

    est_monthly_income = 0
    salary_day = None
    if best_salary and best_salary['months'] >= 2 and best_salary['day_deviation'] <= 5:
        est_monthly_income = best_salary['amount']
        salary_day = best_salary['avg_day']

    # === SPEND ESTIMATION ===
    # Only real debit transactions (not promos)
    real_debits = [f for f in features_list
                   if f['is_debit'] and f.get('amount') and f['amount'] > 0
                   and f['has_txn'] and not f['has_promo']
                   and f.get('_date')]
    total_debit = sum(f['amount'] for f in real_debits)

    dates = [f['_date'] for f in features_list if f.get('_date')]
    if dates:
        span_days = max((max(dates) - min(dates)).days, 1)
        months_span = max(span_days / 30.0, 1)
        est_monthly_spend = total_debit / months_span
    else:
        est_monthly_spend = 0
        months_span = 0
        span_days = 0

    # EMI burden: sum of unique EMI amounts = monthly EMI outgo
    emi_burden = sum(emi_amounts) if emi_amounts else 0
    active_loans = len(emi_amounts)

    print(f"\n  5. INCOME & SPEND ESTIMATION")
    if best_salary:
        day_ok = '✅' if best_salary['day_deviation'] <= 5 else '⚠️'
        print(f"     Est. monthly salary:    Rs.{est_monthly_income:,.0f}  (day ~{salary_day} of month) {day_ok}" if est_monthly_income else f"     Est. monthly salary:    Unable to estimate")
        print(f"     Detection method:       Rs.{best_salary['amount']:,.0f} x{best_salary['count']} across {best_salary['months']} months")
        print(f"     Day consistency:        days={best_salary['days']} (deviation: {best_salary['day_deviation']})")
        print(f"     Sample SMS:             {best_salary['sample']}")
        if len(salary_candidates) > 1:
            print(f"     Other candidates:")
            for sc in salary_candidates[1:3]:
                flag = '✅' if sc['day_deviation'] <= 5 else '❌'
                print(f"       Rs.{sc['amount']:>8,.0f} x{sc['count']} | {sc['months']} months | days={sc['days']} (dev:{sc['day_deviation']}) {flag}")
    else:
        print(f"     Est. monthly salary:    Unable to estimate (no recurring pattern found)")
    print(f"     Est. monthly spend:     {'Rs.' + f'{est_monthly_spend:,.0f}' if est_monthly_spend else 'Unable to estimate'}")
    print(f"     Data span:              {span_days} days ({months_span:.1f} months)" if dates else "     Data span:              N/A")
    print(f"     Total EMI burden/month: {'Rs.' + f'{emi_burden:,.0f}' if emi_burden else 'None'}")
    print(f"     Active loans:           {active_loans}")

    print(f"\n  6. STRESS SIGNALS")
    print(f"     Bounced payments:       {len(bounce_sms)}")
    print(f"     Low balance alerts:     {len(low_bal_sms)}")

    # --- BQ TABLE PREVIEW ---
    print(f"\n{'─'*70}")
    print(f"  BigQuery TABLE PREVIEW (how this row will look)")
    print(f"{'─'*70}")
    bq_row = {
        'profession': prof_display.lower(),
        'est_monthly_income': round(est_monthly_income) if est_monthly_income else None,
        'est_monthly_spend': round(est_monthly_spend) if est_monthly_spend else None,
        'has_emi_or_loan': active_loans > 0,
        'active_loan_count': active_loans,
        'emi_burden_monthly': round(emi_burden) if emi_burden else None,
        'has_credit_card': len(cc_real) > 0,
        'is_investor': len(inv_all) > 0,
        'has_sip': len(sip_sms) > 0,
        'bounce_count': len(bounce_sms),
        'has_low_balance_alerts': len(low_bal_sms) > 0,
        'salary_sms_count': len(salary_sms),
    }
    for k, v in bq_row.items():
        print(f"     {k:25s}  {v}")

    # Show sample SMS for each detection
    print(f"\n{'─'*70}")
    print(f"  SAMPLE SMS (for verification)")
    print(f"{'─'*70}")

    for sms_type in ['SALARY_CREDIT', 'EMI_PAYMENT', 'CREDIT_CARD_TXN', 'INVESTMENT', 'BOUNCE', 'LOW_BALANCE_ALERT', 'LOAN_PROMO', 'CC_PROMO']:
        items = by_type.get(sms_type, [])
        if items:
            print(f"\n  [{sms_type}] ({len(items)} found)")
            for f in items[:3]:
                display = f['body_text'][:120] + ('...' if len(f['body_text']) > 120 else '')
                amt = f'  [Rs.{f["amount"]:,.0f}]' if f['amount'] else ''
                print(f"    > {display}{amt}")

    print(f"\n{'='*70}\n")


def main():
    files = sys.argv[1:] if len(sys.argv) > 1 else sorted(glob.glob('sqllab_*.csv') + glob.glob('*lotta*.csv'))

    if not files:
        print("No CSV files found. Usage: python test_sms_features.py <csv_file>")
        sys.exit(1)

    print(f"\n>>> Testing NEW features only (salary, EMI, CC, investments, stress)")
    print(f">>> Account & balance detection is NOT tested here (already working in pipeline)\n")

    for filename in files:
        if not os.path.exists(filename):
            print(f"  File not found: {filename}")
            continue
        process_file(filename)

    print("Done! Review detections above. If anything looks wrong, we fix the regex before BigQuery.\n")


if __name__ == '__main__':
    main()
