from pathlib import Path
import tempfile,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from app.notifications import NotificationService
from app.incidents.incident_service import IncidentService
with tempfile.TemporaryDirectory() as td:
    db=Path(td)/'registry.db'; ns=NotificationService(db)
    a=ns.create(job_id='job1',severity='warning',title='Profit changed',message='profit changed by -52%',notification_type='data_change',evidence={'changed_metrics':[{'percent_change':-52}]})
    b=ns.create(job_id='job1',severity='critical',title='Profit changed',message='profit changed by -18%',notification_type='data_change',evidence={'changed_metrics':[{'percent_change':-18}]})
    ns.create(job_id='job2',severity='info',title='Other',message='revenue changed by 2%',notification_type='data_change')
    svc=IncidentService(db); items=svc.sync(); assert len(items)==2, items
    inc=max(items,key=lambda x:x['notification_count']); assert inc['notification_count']==2 and inc['severity']=='critical'
    assert len(svc.notifications(inc['incident_id']))==2
    assert svc.transition(inc['incident_id'],'acknowledged')['status']=='acknowledged'
print('=== STEP 52 INCIDENT CORRELATION TEST: PASS ===')
