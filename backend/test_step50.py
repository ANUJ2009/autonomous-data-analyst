import os, tempfile, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))

with tempfile.TemporaryDirectory() as td:
    root=Path(td); os.chdir(root); (root/'output').mkdir()
    source=root/'sales.csv'
    pd.DataFrame({'id':[1,2], 'revenue':[100,200]}).to_csv(source,index=False)
    from app.monitoring.monitor_service import MonitoringService
    from app.notifications import NotificationService
    svc=MonitoringService(root/'output'/'registry.db')
    job=svc.create_job(source, name='Sales Monitor', interval_seconds=60)
    assert job['last_status']=='baseline' and job['last_fingerprint'] and job['last_run_id']
    r1=svc.check_job(job['job_id']); assert r1['changed'] is False and r1['status']=='unchanged'
    pd.DataFrame({'id':[1,2], 'revenue':[100,250]}).to_csv(source,index=False)
    r2=svc.check_job(job['job_id']); assert r2['changed'] is True and r2['status']=='refreshed'
    ns=NotificationService(root/'output'/'registry.db').list(limit=20)
    assert len(ns)>=1 and ns[0]['notification_type']=='data_change'
    n=ns[0]['notification_id']; NotificationService(root/'output'/'registry.db').acknowledge(n)
    assert NotificationService(root/'output'/'registry.db').get(n)['status']=='acknowledged'
    NotificationService(root/'output'/'registry.db').resolve(n)
    assert NotificationService(root/'output'/'registry.db').get(n)['status']=='resolved'
print('=== STEP 50 AUTONOMOUS NOTIFICATION CENTER TEST: PASS ===')
