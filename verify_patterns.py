"""Verify all patterns exist in generated SQL"""
import sys, types
google = types.ModuleType('google'); google.cloud = types.ModuleType('google.cloud')
google.cloud.bigquery = types.ModuleType('google.cloud.bigquery')
google.cloud.bigquery.Client = type('C',(),{})
google.cloud.bigquery.Table = type('T',(),{'__init__':lambda *a,**k:None})
google.cloud.bigquery.SchemaField = type('S',(),{'__init__':lambda *a,**k:None})
google.cloud.bigquery.QueryJobConfig = type('Q',(),{'__init__':lambda *a,**k:None})
sys.modules['google'] = google; sys.modules['google.cloud'] = google.cloud
sys.modules['google.cloud.bigquery'] = google.cloud.bigquery

from run_bq_pipeline import build_profile_sql
sql = build_profile_sql(12)

checks = [
    ('EMI', r'\bemi\b'),
    ('Credit card', 'credit\\s*card'),
    ('Mutual fund', 'mutual\\s*fund'),
    ('SIP', r'\bsip\b'),
    ('Bounce', 'insufficient\\s*fund'),
    ('EPFO', r'\bepfo\b'),
    ('Gig (swiggy)', r'\bswiggy\b'),
    ('GST biz', r'\bgst\s'),
    ('Lakh parsing', 'lakh'),
    ('Crore parsing', 'crore'),
    ('Balance cap', '10000000'),
    ('Salary detection', 'salary_credits'),
    ('Day of month', 'day_of_month'),
    ('STDDEV', 'STDDEV_POP'),
    ('Profession scoring', 'salaried_score'),
    ('Account array', 'ARRAY_AGG'),
]

all_ok = True
for label, pat in checks:
    found = pat in sql
    status = 'FOUND' if found else 'MISSING'
    marker = '  OK' if found else '  FAIL'
    print(f"  {marker}  {label}")
    if not found:
        all_ok = False

print()
if all_ok:
    print("  ALL PATTERNS FOUND - READY FOR BQ!")
else:
    print("  SOME PATTERNS MISSING!")
