"""Generate SQL files: one scan, one table with all columns"""
import sys, types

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

# 1-month test
sql_1m = build_profile_sql(1)
with open('run_pipeline_1month.sql', 'w', encoding='utf-8') as f:
    f.write(sql_1m)
print(f"Written run_pipeline_1month.sql ({len(sql_1m)} chars) - 30 days")

# 12-month full
sql_12m = build_profile_sql(12)
with open('run_pipeline_full.sql', 'w', encoding='utf-8') as f:
    f.write(sql_12m)
print(f"Written run_pipeline_full.sql ({len(sql_12m)} chars) - 360 days")

print(f"\nONE TABLE. ALL COLUMNS. DONE.")
