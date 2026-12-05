from pathlib import Path
import pandas as pd
from app.planner.tool_selector import select_tools
from app.planner.agent_reasoning import build_reasoning_plan
from app.agent_nl import execute_agent_plan

sample = pd.DataFrame({
    'order_date': pd.to_datetime(['2026-01-01','2026-02-01','2026-03-01']),
    'revenue': [100, 120, 150],
    'profit': [20, 30, 35],
    'region': ['North','South','North']
})

p = build_reasoning_plan('Why did revenue increase?', sample)
ts = select_tools('Why did revenue increase?', p, sample)
assert ts['tool_order'][:2] == ['semantic_mapper','root_cause_investigation']
assert 'evidence_validator' in ts['tool_order']

p2 = build_reasoning_plan('Compare North and South revenue', sample)
ts2 = select_tools('Compare North and South revenue', p2, sample)
assert ts2['tool_order'][:2] == ['semantic_mapper','question_engine']

# Real execution regression: selected tools are carried into the plan and the answer remains grounded.
r = execute_agent_plan('Compare North and South revenue', sample, run_id='step38test', output_root='output/runs/step38test')
assert r['agent_execution']['status'] == 'completed'
assert r['agent_execution']['validation']['grounded'] is True
assert r['agent']['plan']['tool_selection']['tool_order'][:2] == ['semantic_mapper','question_engine']
assert any(x['action'] == 'select_tools' and x['status'] == 'completed' for x in r['agent_execution']['trace'])

print('=== STEP 38 DYNAMIC TOOL SELECTION TEST: PASS ===')
print('Root-cause tool plan: PASS')
print('Comparison tool plan: PASS')
print('Selected-tool execution trace: PASS')
print('Grounded execution regression: PASS')
