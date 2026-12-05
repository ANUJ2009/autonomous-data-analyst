from pathlib import Path
import pandas as pd
from app.planner.multi_step_agent import split_compound_question, execute_multi_step_agent

csv = Path('data/sample_sales.csv')
df = pd.read_csv(csv)
parts = split_compound_question('Why did revenue increase and which product contributed most?')
assert len(parts) == 2, parts
assert parts[0].lower().startswith('why did')
assert parts[1].lower().startswith('which')
result = execute_multi_step_agent(
    'Why did revenue increase and which product contributed most?',
    df,
    run_id='step39_test',
    output_root=Path('output') / 'step39_test',
)
assert result['grounded'] is True
assert result['agent_execution']['validation']['steps_completed'] == 2
assert len(result['evidence']['subquestions']) == 2
assert result['agent']['plan']['mode'] == 'multi_step'
print('=== STEP 39 MULTI-STEP AGENT TEST: PASS ===')
print('Subquestions:', result['agent']['subquestion_count'])
print('Grounded:', result['grounded'])
