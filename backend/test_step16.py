from pathlib import Path
import sys
import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from app.semantic.semantic_engine import infer_business_semantics


def main():
    df = pd.read_csv(ROOT / 'data' / 'sample_sales.csv')
    result = infer_business_semantics(df)
    by = {x['column']: x['business_role'] for x in result['column_semantics']}
    expected = {
        'order_id': 'identifier',
        'customer_id': 'identifier',
        'order_date': 'time',
        'product': 'product',
        'category': 'category',
        'region': 'geography',
        'revenue': 'kpi',
        'cost': 'kpi',
        'discount': 'kpi',
        'quantity': 'measure',
    }
    failures = {k:(expected[k], by.get(k)) for k in expected if by.get(k) != expected[k]}
    if failures:
        print('FAIL:', failures)
        raise SystemExit(1)
    print('Detected roles:')
    for k in expected:
        print(f' - {k}: {by[k]}')
    print('Summary:', result['summary'])
    print('=== STEP 16 SEMANTIC INTELLIGENCE TEST: PASS ===')

if __name__ == '__main__':
    main()
