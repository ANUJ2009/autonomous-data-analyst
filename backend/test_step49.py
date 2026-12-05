import os, tempfile, json
from pathlib import Path
import pandas as pd

with tempfile.TemporaryDirectory() as td:
    root=Path(td); os.chdir(root); (root/'output').mkdir()
    source=root/'sales.csv'
    pd.DataFrame({'id':[1,2], 'revenue':[100,200]}).to_csv(source,index=False)
    from app.registry.source_registry import SourceRegistry
    from app.monitoring.monitor_service import MonitoringService
    reg=SourceRegistry(root/'output'/'registry.db')
    sid=reg.create('Sales File', {'type':'file','path':str(source)})['source_id']
    svc=MonitoringService(root/'output'/'registry.db')
    job=svc.create_source_job(sid, interval_seconds=60)
    assert job['last_status']=='baseline' and job['last_fingerprint']
    r1=svc.check_job(job['job_id'])
    assert r1['changed'] is False and r1['status']=='unchanged'
    pd.DataFrame({'id':[1,2], 'revenue':[100,250]}).to_csv(source,index=False)
    r2=svc.check_job(job['job_id'])
    assert r2['changed'] is True and r2['status']=='refreshed'
    r3=svc.check_job(job['job_id'])
    assert r3['changed'] is False and r3['status']=='unchanged'
    events=svc.list_events(job['job_id'])
    assert any(e['event_type']=='refresh' and e['status']=='success' for e in events)
print('=== STEP 49 CHANGE-AWARE CONNECTOR MONITORING TEST: PASS ===')
