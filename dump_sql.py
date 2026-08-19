"""Dump the full SQL for manual review"""
import sys, types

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

from run_bq_pipeline import build_profile_sql
sql = build_profile_sql(12)
with open('profile_query.sql', 'w', encoding='utf-8') as f:
    f.write(sql)
print(f"Written {len(sql)} chars to profile_query.sql")
