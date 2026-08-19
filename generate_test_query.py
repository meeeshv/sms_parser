"""Generate both 34-day and 90-day test SQLs — all users, no user_id filter."""
import sys, types

# Mock google.cloud.bigquery so we can import run_bq_pipeline
google = types.ModuleType('google')
google.cloud = types.ModuleType('google.cloud')
google.cloud.bigquery = types.ModuleType('google.cloud.bigquery')
google.cloud.bigquery.Client = type('Client', (), {})
google.cloud.bigquery.Table = type('T', (), {'__init__': lambda *a, **k: None})
google.cloud.bigquery.SchemaField = type('S', (), {'__init__': lambda *a, **k: None})
google.cloud.bigquery.QueryJobConfig = type('Q', (), {'__init__': lambda *a, **k: None})
sys.modules['google'] = google
sys.modules['google.cloud'] = google.cloud
sys.modules['google.cloud.bigquery'] = google.cloud.bigquery

from run_bq_pipeline import build_profile_sql

# --- 34-day test ---
sql_34 = build_profile_sql(1)
sql_34 = sql_34.replace(
    "received_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 30 DAY)",
    "received_at >= TIMESTAMP('2026-01-29') AND received_at <= TIMESTAMP('2026-03-04')"
)
with open('run_pipeline_34day_test.sql', 'w', encoding='utf-8') as f:
    f.write(sql_34)
print(f"Written run_pipeline_34day_test.sql ({len(sql_34)} chars) - 34 days")

# --- 90-day test ---
sql_90 = build_profile_sql(3)
sql_90 = sql_90.replace(
    "received_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 90 DAY)",
    "received_at >= TIMESTAMP('2025-12-04') AND received_at <= TIMESTAMP('2026-03-04')"
)
with open('run_pipeline_90day_test.sql', 'w', encoding='utf-8') as f:
    f.write(sql_90)
print(f"Written run_pipeline_90day_test.sql ({len(sql_90)} chars) - 90 days")

# --- Verify both match main SQL logic ---
sql_main = build_profile_sql(1)
# Strip date filters and compare logic
def strip_date(s):
    import re
    return re.sub(r"received_at >= .*?\n", "DATE_PLACEHOLDER\n", s)

main_stripped = strip_date(sql_main)
t34_stripped = strip_date(sql_34)
t90_stripped = strip_date(sql_90)

if main_stripped == t34_stripped == t90_stripped:
    print("\nALL THREE SQLs have IDENTICAL logic (only date filter differs)")
else:
    print("\nWARNING: Logic differs!")
    if main_stripped != t34_stripped:
        print("  34-day differs from main")
    if main_stripped != t90_stripped:
        print("  90-day differs from main")
