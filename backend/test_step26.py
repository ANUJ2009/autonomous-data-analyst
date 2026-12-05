from pathlib import Path
import tempfile, time
import pandas as pd
from app.monitoring.monitor_service import MonitoringService

with tempfile.TemporaryDirectory() as td:
    root=Path(td); src=root/'sales.csv'
    pd.DataFrame({'order_date':['2026-01-01','2026-02-01'],'product':['A','B'],'revenue':[100,200],'cost':[60,120],'quantity':[1,2]}).to_csv(src,index=False)
    db=root/'monitor.db'
    svc=MonitoringService(db)
    job=svc.create_job(str(src),'Test Monitor',60)
    first=svc.check_job(job['job_id'],force=True)
    assert first['status']=='refreshed'
    base=svc.get_job(job['job_id'])
    pd.DataFrame({'order_date':['2026-01-01','2026-02-01','2026-03-01'],'product':['A','B','C'],'revenue':[100,200,400],'cost':[60,120,200],'quantity':[1,2,4]}).to_csv(src,index=False)
    second=svc.check_job(job['job_id'])
    assert second['status']=='refreshed'
    assert second['refresh']['previous_run_id']==base['last_run_id']
    events=svc.list_events(job['job_id'])
    assert len(events)>=2
print('=== STEP 26 AUTONOMOUS MONITORING TEST: PASS ===')
print('Jobs:', 1)
print('Events:', len(events))
print('Refresh detected:', second['status']=='refreshed')
