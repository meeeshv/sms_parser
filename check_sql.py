"""Quick syntax check - generate the profile SQL and validate"""
import sys
import types

# Mock google.cloud.bigquery so import works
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

try:
    sql = build_profile_sql(12)
    print(f"SQL generated successfully: {len(sql)} chars")
    print(f"\nFirst 300 chars:\n{sql[:300]}")
    print(f"\n...\n\nLast 300 chars:\n{sql[-300:]}")
    
    # Check for common issues
    if '{{' in sql or '}}' in sql:
        print("\nWARNING: Found unresolved {{ or }} in SQL")
    if '{' in sql and '}' in sql:
        # Check for unformatted f-string vars
        import re
        unresolved = re.findall(r'\{[a-zA-Z_]+\}', sql)
        if unresolved:
            print(f"\nERROR: Unresolved variables: {unresolved}")
        else:
            print("\nNo unresolved variables found.")
    print("\nSQL GENERATION: OK")
except Exception as e:
    print(f"ERROR generating SQL: {e}")
    import traceback
    traceback.print_exc()
