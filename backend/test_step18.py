from pathlib import Path
import sys
import pandas as pd
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from app.question.question_service import answer_complex_question
from app.investigation.root_cause import investigate_change

def main():
    df=pd.read_csv(ROOT/'data'/'sample_sales.csv')
    q='Why did revenue increase and what were the main drivers?'
    result=answer_complex_question(df,q,'step18test',ROOT/'output'/'runs'/'step18test')
    assert result['intent']=='root_cause_investigation'
    assert result['grounded'] is True
    assert result['evidence']['metric']=='revenue'
    assert len(result['evidence']['drivers']) >= 1
    assert 'causation' in result['note'].lower()
    direct=investigate_change(df,'Why did revenue change?')
    assert direct['evidence']['delta'] != 0
    print('Intent:',result['intent'])
    print('Metric:',result['evidence']['metric'])
    print('Change:',result['evidence']['delta'], result['evidence']['percent_change'])
    print('Top driver:',result['evidence']['drivers'][0]['dimension'],result['evidence']['drivers'][0]['strongest_segment']['segment'])
    print('=== STEP 18 ROOT-CAUSE INVESTIGATION TEST: PASS ===')
if __name__=='__main__': main()
