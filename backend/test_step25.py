from pathlib import Path
import pandas as pd
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)
base = Path('data/sample_sales.csv')
df = pd.read_csv(base)
updated = df.copy()
updated['revenue'] = updated['revenue'] * 1.10
updated_path = Path('output/step25_refresh_test.csv')
updated_path.parent.mkdir(parents=True, exist_ok=True)
updated.to_csv(updated_path, index=False)

r1 = client.post('/api/analyze', files={'file': ('step25_base.csv', base.read_bytes(), 'text/csv')})
assert r1.status_code == 200, r1.text
run1 = r1.json()['run_id']
r2 = client.post('/api/refresh', params={'previous_run_id': run1}, files={'file': ('step25_refresh.csv', updated_path.read_bytes(), 'text/csv')})
assert r2.status_code == 200, r2.text
payload = r2.json()
assert payload['refresh']['previous_run_id'] == run1
assert payload['refresh']['summary']['status'] == 'changed'
assert any(x['metric'] == 'revenue' for x in payload['refresh']['summary']['changed_metrics'])
print('=== STEP 25 DATA REFRESH TEST: PASS ===')
print('Previous run:', run1)
print('Current run:', payload['run_id'])
print('Revenue change detected: PASS')
