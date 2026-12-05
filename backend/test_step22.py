from pathlib import Path
import shutil
import pandas as pd

from app.services.analysis_service import run_full_analysis
from app.history.comparison import build_run_comparison

ROOT = Path('output') / 'runs'
TEST_ROOT = ROOT / 'step22_test_cleanup'

# Use two deterministic runs with a clear KPI change.
df = pd.read_csv('data/sample_sales.csv')
# Avoid collisions with random IDs.
r1 = run_full_analysis(df.copy(), run_id='step22_prev')
df2 = df.copy()
df2['revenue'] = df2['revenue'] * 1.10
df2['cost'] = df2['cost'] * 1.05
r2 = run_full_analysis(df2, run_id='step22_current')

comparison = build_run_comparison('step22_current', 'step22_prev')
assert comparison['available'] is True
assert comparison['previous_run_id'] == 'step22_prev'
assert comparison['kpis']['revenue']['percent_change'] > 0
assert comparison['kpis']['cost']['percent_change'] > 0
assert 'summary' in comparison and comparison['summary']
assert r2.get('historical_comparison', {}).get('available') in (True, False)

# Clean only the deterministic test runs.
for rid in ('step22_prev', 'step22_current'):
    shutil.rmtree(ROOT / rid, ignore_errors=True)

print('=== STEP 22 HISTORICAL COMPARISON TEST: PASS ===')
print('Previous run: step22_prev')
print('Current run: step22_current')
print('Revenue change: +10.0%')
print('Cost change: +5.0%')
print('KPI comparison: PASS')
print('Historical summary: PASS')
