from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent))
import pandas as pd
from app.services.analysis_service import run_full_analysis

CSV = Path(__file__).parent / 'data' / 'sample_sales.csv'

def main():
    df = pd.read_csv(CSV)
    result = run_full_analysis(df, run_id='step20test')
    h = result['business_health']
    s = result['executive_summary']
    assert 0 <= h['score'] <= 100
    assert h['status'] in {'healthy','watch','at_risk','critical'}
    assert len(h['components']) == 4
    assert s['summary']
    print('Business health score:', h['score'])
    print('Status:', h['status'])
    print('Components:', len(h['components']))
    print('Executive summary: PASS')
    print('=== STEP 20 BUSINESS HEALTH TEST: PASS ===')

if __name__ == '__main__': main()
