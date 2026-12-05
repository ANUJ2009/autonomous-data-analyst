from fastapi.testclient import TestClient
from app.main import app
from app.registry.registry import AnalysisRegistry

client = TestClient(app)

r = client.get('/api/health')
assert r.status_code == 200

with open('data/sample_sales.csv', 'rb') as f:
    r = client.post('/api/analyze', files={'file': ('sample_sales.csv', f, 'text/csv')})
assert r.status_code == 200, r.text[:1000]
data = r.json()
assert data['dataset'].get('dataset_id')

ds = client.get('/api/datasets')
assert ds.status_code == 200 and ds.json()['datasets']

did = data['dataset']['dataset_id']
detail = client.get(f'/api/datasets/{did}')
assert detail.status_code == 200 and detail.json()['dataset_id'] == did

runs = client.get('/api/registry/runs')
assert runs.status_code == 200 and any(x['run_id'] == data['run_id'] for x in runs.json()['runs'])

run = client.get(f'/api/registry/runs/{data["run_id"]}')
assert run.status_code == 200 and run.json()['dataset_id'] == did

print('=== STEP 23 PERSISTENT REGISTRY TEST: PASS ===')
print('Dataset ID:', did)
print('Run ID:', data['run_id'])
print('Datasets:', len(ds.json()['datasets']))
print('Registered runs:', len(runs.json()['runs']))
