import sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from app.planner.agent_reasoning import build_reasoning_plan

sample = pd.DataFrame({
    'order_date': pd.to_datetime(['2026-01-01','2026-02-01']),
    'revenue': [100, 120], 'profit':[20,30], 'region':['North','South']
})

p1 = build_reasoning_plan('Why did revenue increase?', sample)
assert p1['intent'] == 'root_cause'
assert len(p1['steps']) >= 5
assert any(x['action']=='decompose_by_segments' for x in p1['steps'])

p2 = build_reasoning_plan('Compare North and South revenue', sample)
assert p2['intent'] == 'comparison'

p3 = build_reasoning_plan('Show revenue trend over time', sample)
assert p3['intent'] == 'trend'

print('=== STEP 34 AGENT REASONING TEST: PASS ===')
print('Root-cause plan: PASS')
print('Comparison plan: PASS')
print('Trend plan: PASS')
print('Plan validation: PASS')
