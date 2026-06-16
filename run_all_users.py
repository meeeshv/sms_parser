"""
run_all_users.py
----------------
Batch runner for the SMS parser pipeline.

HOW IT WORKS
------------
1. Reads a single input CSV (with multiple user IDs).
2. Extracts all unique user IDs from it.
3. Skips users whose output already exists  (memory / cache).
4. Runs the pipeline for every new user found.

OUTPUT per user (in outputs/<user_id>/):
   - <user_id>_bank_account_specifications.csv
   - <user_id>_transaction_log.csv

Usage:
    python -X utf8 run_all_users.py

To re-run a user:  delete  outputs/<user_id>/  and run again.
To use a different CSV: change INPUT_CSV below.
"""

import os
import subprocess
import sys
import pandas as pd
from datetime import datetime

# ── CONFIG ────────────────────────────────────────────────────────────────────
INPUT_CSV     = r'C:\Users\laban\Downloads\sqllab_untitled_query_2_20260603T073349.csv'
PIPELINE_FILE = 'bank_analyzer_hybrid.py'
OUTPUT_CHECK  = '_bank_account_specifications.csv'   # suffix that signals "already done"

# ── Load CSV and extract unique user IDs ──────────────────────────────────────
if not os.path.exists(INPUT_CSV):
    print(f"❌  Input CSV not found: {INPUT_CSV}")
    sys.exit(1)

print(f"📂 Reading: {INPUT_CSV}")
df_input = pd.read_csv(INPUT_CSV, usecols=['user_id'])
user_ids  = sorted(df_input['user_id'].dropna().astype(str).unique().tolist())

if not user_ids:
    print("❌  No user_ids found in CSV.")
    sys.exit(1)

# ── Summary header ────────────────────────────────────────────────────────────
print("=" * 70)
print("  SMS PARSER — BATCH RUNNER")
print(f"  Found {len(user_ids)} unique user(s)  |  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print("=" * 70)
for uid in user_ids:
    output_flag = os.path.join('outputs', uid, f'{uid}{OUTPUT_CHECK}')
    status = '✅ done' if os.path.exists(output_flag) else '🆕 new'
    print(f"   {status}  {uid}")
print()

results = []

for i, user_id in enumerate(user_ids, 1):

    print(f"[{i}/{len(user_ids)}] User: {user_id}")

    # ── Memory check — already processed? ────────────────────────────────────
    output_flag = os.path.join('outputs', user_id, f'{user_id}{OUTPUT_CHECK}')

    if os.path.exists(output_flag):
        print(f"  ⏭️   Already processed — skipping")
        print(f"       (delete outputs/{user_id}/ to force a rerun)")
        results.append({'user_id': user_id, 'status': 'SKIPPED (already done)'})
        print()
        continue

    # ── Run pipeline ──────────────────────────────────────────────────────────
    print(f"  🚀  Running pipeline...")
    print("-" * 70)

    proc = subprocess.run(
        [sys.executable, '-X', 'utf8', PIPELINE_FILE,
         '--csv', INPUT_CSV, '--user_id', user_id],
        capture_output=False   # stream output live to terminal
    )

    print("-" * 70)
    if proc.returncode == 0:
        out_dir = os.path.join('outputs', user_id)
        print(f"  ✅  Done  →  {out_dir}/")
        results.append({'user_id': user_id, 'status': 'SUCCESS'})
    else:
        print(f"  ❌  Failed (exit code {proc.returncode})")
        results.append({'user_id': user_id, 'status': f'FAILED (exit {proc.returncode})'})
    print()

# ── Final summary ─────────────────────────────────────────────────────────────
print("=" * 70)
print("  BATCH SUMMARY")
print("=" * 70)
for r in results:
    if r['status'] == 'SUCCESS':
        icon = '✅'
    elif 'SKIPPED' in r['status']:
        icon = '⏭️ '
    else:
        icon = '❌'
    print(f"  {icon}  {r['user_id']:<28}  {r['status']}")
print("=" * 70)
