from pathlib import Path
import pandas as pd
from app.agent_nl import answer_agent_question
from app.planner.multi_step_agent import execute_multi_step_agent
from app.agent_confidence import assess_confidence

csv = Path('data/sample_sales.csv')
df = pd.read_csv(csv)

r = answer_agent_question(df, 'Why did revenue increase?', run_id='step40_test', output_root=Path('output')/'step40_test', persist_memory=False)
assert 'confidence' in r
assert 0 <= r['confidence']['score'] <= 1
assert r['confidence']['level'] in {'low','medium','high'}
assert any('causation' in x.lower() for x in r['confidence']['uncertainty'])

m = execute_multi_step_agent('Why did revenue increase and which product contributed most?', df, run_id='step40_multi', output_root=Path('output')/'step40_multi')
assert 'confidence' in m
assert 0 <= m['confidence']['score'] <= 1
assert m['confidence']['level'] in {'low','medium','high'}

print('=== STEP 40 CONFIDENCE & UNCERTAINTY TEST: PASS ===')
print('Root-cause confidence:', r['confidence']['score'], r['confidence']['level'])
print('Multi-step confidence:', m['confidence']['score'], m['confidence']['level'])
print('Causality uncertainty: PASS')
