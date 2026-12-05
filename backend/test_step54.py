import sqlite3
from pathlib import Path
from datetime import datetime, timezone, timedelta
from app.incidents.incident_service import IncidentService
from app.incidents.escalation import IncidentEscalationService

p=Path('output/step54_test.db')
if p.exists(): p.unlink()
inc=IncidentService(p)
with sqlite3.connect(p) as c:
    old=(datetime.now(timezone.utc)-timedelta(minutes=25)).isoformat()
    c.execute("INSERT INTO incidents(incident_id,incident_key,job_id,title,severity,priority_score,status,notification_count,first_seen,last_seen,summary,evidence_json) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
      ('inc_step54','key_step54','job_step54','Revenue SLA test','warning',57.5,'open',3,old,old,'SLA test','{}'))
svc=IncidentEscalationService(p)
r=svc.evaluate()
assert r['count']==1, r
assert r['escalated'][0]['to_level']==1
with sqlite3.connect(p) as c:
    row=c.execute("SELECT escalation_level,owner_queue FROM incidents WHERE incident_id='inc_step54'").fetchone()
assert row[0]==1 and row[1]=='operations', row
history=svc.list('inc_step54')
assert len(history)==1 and history[0]['to_level']==1
print('=== STEP 54 INCIDENT ESCALATION TEST: PASS ===')
print('Escalations:', len(history))
print('Level:', row[0])
print('Owner queue:', row[1])
