from pathlib import Path
import pandas as pd
from app.agent_nl import answer_agent_question
from app.planner.multi_step_agent import execute_multi_step_agent

csv = Path('data/sample_sales.csv')
df = pd.read_csv(csv)

r = answer_agent_question(df, 'Why did revenue increase?', run_id='step41_test', output_root=Path('output')/'step41_test', persist_memory=False)
c = r['confidence']
assert c['level'] in {'low','medium','high'}
assert 0 <= c['score'] <= 1
for key in ['evidence_strength','sample_coverage','data_quality','statistical_strength','source_reliability']:
    assert key in c['dimensions']
    assert 0 <= c['dimensions'][key]['score'] <= 1
assert any('small' in x.lower() or 'coverage' in x.lower() for x in c['uncertainty'])
assert any('causation' in x.lower() for x in c['uncertainty'])

m = execute_multi_step_agent('Why did revenue increase and which product contributed most?', df, run_id='step41_multi', output_root=Path('output')/'step41_multi')
mc = m['confidence']
assert 'dimensions' in mc
assert mc.get('aggregation',{}).get('policy') == 'bounded_by_weakest_subanswer'
assert 0 <= mc['score'] <= 1
print('=== STEP 41 EXPLAINABLE CONFIDENCE TEST: PASS ===')
print('Root confidence:', c['score'], c['level'])
print('Dimensions:', ', '.join(c['dimensions'].keys()))
print('Multi-step confidence:', mc['score'], mc['level'])
