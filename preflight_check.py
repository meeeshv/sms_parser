"""Final pre-BQ checklist — validates both SQL queries generate cleanly"""
import sys, types

# Mock bigquery
google = types.ModuleType('google')
google.cloud = types.ModuleType('google.cloud')
google.cloud.bigquery = types.ModuleType('google.cloud.bigquery')
google.cloud.bigquery.Client = type('Client', (), {})
google.cloud.bigquery.Table = type('Table', (), {'__init__': lambda *a, **k: None})
google.cloud.bigquery.SchemaField = type('SchemaField', (), {'__init__': lambda *a, **k: None})
google.cloud.bigquery.QueryJobConfig = type('QueryJobConfig', (), {'__init__': lambda *a, **k: None})
sys.modules['google'] = google
sys.modules['google.cloud'] = google.cloud
sys.modules['google.cloud.bigquery'] = google.cloud.bigquery

from run_bq_pipeline import build_sql, build_profile_sql
import re

issues = []
passed = []

# === CHECK 1: Both SQLs generate ===
try:
    sql1 = build_sql(12)
    passed.append(f"build_sql() OK ({len(sql1)} chars)")
except Exception as e:
    issues.append(f"build_sql() FAILED: {e}")
    sql1 = ""

try:
    sql2 = build_profile_sql(12)
    passed.append(f"build_profile_sql() OK ({len(sql2)} chars)")
except Exception as e:
    issues.append(f"build_profile_sql() FAILED: {e}")
    sql2 = ""

# === CHECK 2: No unresolved f-string vars ===
for name, sql in [("balance SQL", sql1), ("profile SQL", sql2)]:
    unresolved = re.findall(r'\{[a-zA-Z_]+\}', sql)
    if unresolved:
        issues.append(f"{name}: Unresolved vars: {unresolved}")
    else:
        passed.append(f"{name}: No unresolved vars")

# === CHECK 3: Regex curly braces properly escaped ===
for name, sql in [("balance SQL", sql1), ("profile SQL", sql2)]:
    # In generated SQL, {4} should appear as {4}, not {{4}}
    bad_braces = re.findall(r'\{\{[0-9,]+\}\}', sql)
    if bad_braces:
        issues.append(f"{name}: Unescaped double braces: {bad_braces}")
    else:
        passed.append(f"{name}: Regex braces OK")

# === CHECK 4: Key CTEs present in profile SQL ===
required_ctes = [
    'parsed AS', 'dlt_filtered AS', 'with_bank AS', 'with_features AS',
    'classified AS', 'real_bank_sms AS', 'account_agg AS',
    'salary_credits AS', 'salary_candidates AS', 'best_salary AS',
    'feature_agg AS', 'scored AS', 'user_profile AS'
]
for cte in required_ctes:
    if cte in sql2:
        passed.append(f"CTE '{cte.replace(' AS', '')}' found")
    else:
        issues.append(f"MISSING CTE: '{cte}'")

# === CHECK 5: Key output columns ===
output_cols = [
    'profession', 'profession_score', 'est_monthly_income', 'salary_day_of_month',
    'est_monthly_spend', 'has_emi_or_loan', 'active_loan_count', 'emi_burden_monthly',
    'has_credit_card', 'is_investor', 'has_sip', 'bounce_count',
    'has_low_balance_alerts', 'epfo_pf_detected', 'salary_sms_count',
    'total_balance', 'account_count', 'data_span_days', 'sms_analyzed'
]
for col in output_cols:
    if col in sql2:
        passed.append(f"Column '{col}' found")
    else:
        issues.append(f"MISSING column: '{col}'")

# === CHECK 6: Key regex patterns present ===
key_patterns = [
    ('salary', r'salary'),
    ('EMI', r'\\bemi\\b'),
    ('credit card', r'credit\\s\*card'),
    ('investment', r'mutual\\s\*fund'),
    ('SIP', r'\\bsip\\b'),
    ('bounce', r'insufficient\\s\*fund'),
    ('low balance', r'balance.*low'),
    ('EPFO', r'\\bepfo\\b'),
    ('gig platform', r'\\bswiggy\\b'),
    ('business GST', r'\\bgst\\s'),
    ('lakh', r'lakh'),
    ('crore', r'crore'),
    ('balance cap 10M', r'10000000'),
]
for label, pattern in key_patterns:
    if pattern in sql2:
        passed.append(f"Pattern '{label}' found")
    else:
        issues.append(f"MISSING pattern: '{label}'")

# === CHECK 7: Table references ===
for table in ['user_sms_messages', 'bank_sender_mapping', 'user_financial_profiles', 'user_bank_balances']:
    found_in = []
    if table in sql1: found_in.append('balance')
    if table in sql2: found_in.append('profile')
    if found_in:
        passed.append(f"Table '{table}' referenced in: {', '.join(found_in)}")
    elif table in ['user_financial_profiles']:
        if table in sql2:
            passed.append(f"Table '{table}' in profile SQL")
        else:
            issues.append(f"MISSING table reference: '{table}'")

# === RESULTS ===
print(f"\n{'='*60}")
print(f"  PRE-BQ CHECKLIST")
print(f"{'='*60}")
print(f"\n  ✅ PASSED: {len(passed)}")
for p in passed:
    print(f"    ✓ {p}")

if issues:
    print(f"\n  ❌ ISSUES: {len(issues)}")
    for i in issues:
        print(f"    ✗ {i}")
else:
    print(f"\n  ❌ ISSUES: 0")

print(f"\n{'='*60}")
if not issues:
    print(f"  🚀 READY FOR BQ!")
else:
    print(f"  ⚠️  FIX {len(issues)} ISSUE(S) BEFORE BQ")
print(f"{'='*60}")
