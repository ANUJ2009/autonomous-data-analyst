import sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app.agent_nl as agent

sample = pd.DataFrame({
    'order_date': pd.to_datetime(['2026-01-01','2026-02-01','2026-03-01']),
    'revenue': [100, 120, 150],
    'profit': [20, 30, 35],
    'region': ['North','South','North']
})

original = agent.answer_agent_question
calls = {'n': 0}

def flaky(df, question, run_id=None, output_root='output/runs', source_ids=None):
    calls['n'] += 1
    if calls['n'] == 1:
        raise ValueError('I could not identify the business metric for the root-cause question.')
    return original(df, question, run_id, output_root, source_ids)

agent.answer_agent_question = flaky
r = agent.execute_agent_plan('Why did the business performance change?', sample, run_id='step36test', output_root='output/runs/step36test')
assert r['agent_execution']['status'] == 'completed'
assert r['agent_execution']['recovery_used'] is True
assert any(x['action'] == 'diagnose_failure' and x['status'] == 'completed' for x in r['agent_execution']['trace'])
assert any(x['action'] == 'select_recovery_strategy' and x['status'] == 'completed' for x in r['agent_execution']['trace'])
assert r['agent_execution']['validation']['grounded'] is True

agent.answer_agent_question = original
r2 = agent.execute_agent_plan('Compare North and South revenue', sample, run_id='step36test2', output_root='output/runs/step36test2')
assert r2['agent_execution']['status'] == 'completed'
assert r2['agent_execution']['recovery_used'] is False

print('=== STEP 36 SELF-CORRECTION TEST: PASS ===')
print('Failure diagnosis: PASS')
print('Alternate strategy selection: PASS')
print('Recovery retry: PASS')
print('Evidence validation after recovery: PASS')
