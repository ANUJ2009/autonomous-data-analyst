from pathlib import Path
import pandas as pd
from app.agent_nl import answer_agent_question
from app.planner.multi_step_agent import execute_multi_step_agent
from app.confidence_calibration import calibrate_confidence

csv = Path('data/sample_sales.csv')
df = pd.read_csv(csv)

r = answer_agent_question(df, 'Why did revenue increase?', run_id='step42_test', output_root=Path('output')/'step42_test', persist_memory=False)
c = r['confidence']
assert 'calibration' in c
assert 0 <= c['score'] <= 1
assert c['calibration']['calibrated_score'] == c['score']
assert c['calibration']['raw_score'] >= c['score']
assert any('causality' in x.lower() for x in c['calibration']['adjustments'])
assert any('causation' in x.lower() for x in c['uncertainty'])
assert c['level'] in {'low','medium','high'}

# Small observational samples must not look artificially high-confidence.
small = pd.concat([df.head(3), df.tail(2)], ignore_index=True).copy()
s = answer_agent_question(small, 'Why did revenue increase?', run_id='step42_small', output_root=Path('output')/'step42_small', persist_memory=False)
sc = s['confidence']
assert sc['score'] <= 0.68
assert any('fewer than 10' in x.lower() for x in sc['calibration']['adjustments'])

m = execute_multi_step_agent('Why did revenue increase and which product contributed most?', df, run_id='step42_multi', output_root=Path('output')/'step42_multi')
mc = m['confidence']
assert 'calibration' in mc
assert mc.get('aggregation',{}).get('policy') == 'bounded_by_weakest_subanswer'
assert mc['calibration']['calibrated_score'] == mc['score']
assert 0 <= mc['score'] <= 1

print('=== STEP 42 CONFIDENCE CALIBRATION TEST: PASS ===')
print('Root raw/calibrated:', c['calibration']['raw_score'], c['score'], c['level'])
print('Small sample calibrated:', sc['score'], sc['level'])
print('Multi-step calibrated:', mc['score'], mc['level'])
print('Conservative caps + next-evidence guidance: PASS')
