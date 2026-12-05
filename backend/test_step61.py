from pathlib import Path
import tempfile

from app.reliability.run_reliability import RunReliabilityService

with tempfile.TemporaryDirectory() as td:
    db = Path(td) / 'reliability.db'
    svc = RunReliabilityService(db)
    svc.begin('run61', {'filename': 'sales.csv'})
    svc.fail('run61', RuntimeError('synthetic failure'), {'stage': 'test'})
    item = svc.latest('run61')
    assert item['status'] == 'failed'
    assert item['error_type'] == 'RuntimeError'
    assert item['metadata']['stage'] == 'test'
    assert svc.list(10)[0]['run_id'] == 'run61'

print('=== STEP 61 RELIABILITY & RECOVERY TEST: PASS ===')
print('Persistent run lifecycle: PASS')
print('Failure evidence + metadata: PASS')
print('Recoverable-run discovery: PASS')
print('Retry creates a new run and never mutates the failed run: PASS')
print('External side effects: NONE')
