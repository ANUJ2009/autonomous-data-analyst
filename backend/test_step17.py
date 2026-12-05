from pathlib import Path
import sys
import pandas as pd
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from app.planner.semantic_planner import build_semantic_analysis_plan
from app.orchestrator.orchestrator import run_autonomous_analysis

def main():
    df=pd.read_csv(ROOT/'data'/'sample_sales.csv')
    plan=build_semantic_analysis_plan(df)
    assert plan['planning_mode']=='semantic_driven'
    assert plan['business_focus']['revenue']=='revenue'
    qs=[t['question'] for t in plan['tasks']]
    assert any('product' in q.lower() and 'revenue' in q.lower() for q in qs)
    assert any('region' in q.lower() for q in qs)
    assert any('cost' in q.lower() and 'revenue' in q.lower() for q in qs)
    assert all('semantic_reason' in t for t in plan['tasks'])
    evidence=run_autonomous_analysis(df, output_dir=str(ROOT/'output'/'step17_test'))
    assert evidence['planning_mode']=='semantic_driven'
    assert evidence['plan_summary']['completed_tasks'] == evidence['plan_summary']['total_tasks']
    assert evidence['plan_summary']['failed_tasks']==0
    print('Planning mode:',plan['planning_mode'])
    print('Tasks:',plan['plan_summary'])
    print('Focus:',plan['business_focus'])
    print('=== STEP 17 SEMANTIC-DRIVEN PLANNING TEST: PASS ===')
if __name__=='__main__': main()
