import sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from app.agent_nl import execute_agent_plan

sample = pd.DataFrame({
    'order_date': pd.to_datetime(['2026-01-01','2026-02-01','2026-03-01']),
    'revenue': [100, 120, 150],
    'profit': [20, 30, 35],
    'region': ['North','South','North']
})

r = execute_agent_plan('Why did revenue increase?', sample, run_id='step35test', output_root='output/runs/step35test')
assert r['agent_execution']['status'] == 'completed'
assert r['agent_execution']['validation']['grounded'] is True
assert r['agent_execution']['validation']['evidence_present'] is True
assert len(r['agent_execution']['trace']) >= 5
assert any(x['action'] == 'validate_evidence' and x['status'] == 'completed' for x in r['agent_execution']['trace'])

r2 = execute_agent_plan('Compare North and South revenue', sample, run_id='step35test', output_root='output/runs/step35test')
assert r2['agent_execution']['status'] == 'completed'
assert r2['agent_execution']['recovery_used'] is False

print('=== STEP 35 AGENT EXECUTION TEST: PASS ===')
print('Plan execution: PASS')
print('Evidence validation: PASS')
print('Recovery framework: PASS')
print('Comparison execution: PASS')
