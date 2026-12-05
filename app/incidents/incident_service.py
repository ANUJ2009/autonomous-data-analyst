from __future__ import annotations
import hashlib, json, re, sqlite3
from pathlib import Path
from typing import Any
from uuid import uuid4

class IncidentService:
    """Correlates related persistent notifications into evidence-backed incidents."""
    def __init__(self, db_path: str | Path = 'output/registry.db'):
        self.db_path=Path(db_path); self.db_path.parent.mkdir(parents=True, exist_ok=True)
        from app.incidents.schema import ensure_incident_schema
        ensure_incident_schema(self.db_path)
    def _connect(self):
        from app.incidents.schema import connect
        return connect(self.db_path)
    @staticmethod
    def _key(n: dict[str,Any]) -> str:
        msg=str(n.get('message') or '').lower()
        msg=re.sub(r'[-+]?\d+(?:\.\d+)?%?', '<value>', msg)
        msg=re.sub(r'\s+',' ',msg).strip()
        raw='|'.join([str(n.get('job_id') or 'global'),str(n.get('notification_type') or 'monitoring'),msg])
        return hashlib.sha256(raw.encode()).hexdigest()[:24]
    @staticmethod
    def _rank(s): return {'info':1,'warning':2,'critical':3}.get(str(s).lower(),1)
    def sync(self, limit=500):
        with self._connect() as c:
            rows=c.execute('SELECT * FROM notifications ORDER BY created_at ASC LIMIT ?', (max(1,min(int(limit),2000)),)).fetchall()
        groups={}
        for r in rows: groups.setdefault(self._key(dict(r)),[]).append(dict(r))
        for key, items in groups.items():
            job_id=items[-1].get('job_id'); sev=max((str(x.get('severity','info')).lower() for x in items), key=self._rank)
            score=max(float(x.get('priority_score') or 0) for x in items)
            status='open' if any(x.get('status')!='resolved' for x in items) else 'resolved'
            title=items[-1].get('title') or 'Correlated monitoring incident'
            summary=f"{len(items)} related notification(s); latest: {items[-1].get('message','')}"
            evidence={'notification_ids':[x['notification_id'] for x in items], 'max_priority_score':score}
            with self._connect() as c:
                row=c.execute('SELECT incident_id FROM incidents WHERE incident_key=?',(key,)).fetchone()
                if row:
                    iid=row['incident_id']
                    c.execute('''UPDATE incidents SET job_id=?,title=?,severity=?,priority_score=?,status=?,notification_count=?,first_seen=?,last_seen=?,summary=?,evidence_json=?,updated_at=CURRENT_TIMESTAMP WHERE incident_id=?''',(job_id,title,sev,score,status,len(items),items[0].get('created_at'),items[-1].get('created_at'),summary,json.dumps(evidence),iid))
                else:
                    iid='inc_'+uuid4().hex[:12]
                    c.execute('''INSERT INTO incidents(incident_id,incident_key,job_id,title,severity,priority_score,status,notification_count,first_seen,last_seen,summary,evidence_json) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',(iid,key,job_id,title,sev,score,status,len(items),items[0].get('created_at'),items[-1].get('created_at'),summary,json.dumps(evidence)))
                for n in items: c.execute('INSERT OR IGNORE INTO incident_notifications(incident_id,notification_id) VALUES(?,?)',(iid,n['notification_id']))
        return self.list()
    def list(self,status=None,job_id=None,limit=50):
        q='SELECT * FROM incidents'; clauses=[]; args=[]
        if status: clauses.append('status=?'); args.append(status)
        if job_id: clauses.append('job_id=?'); args.append(job_id)
        if clauses:q+=' WHERE '+' AND '.join(clauses)
        q+=' ORDER BY priority_score DESC,last_seen DESC LIMIT ?'; args.append(max(1,min(int(limit),200)))
        with self._connect() as c: rows=c.execute(q,args).fetchall()
        return [self._dict(r) for r in rows]
    def get(self,iid):
        with self._connect() as c: r=c.execute('SELECT * FROM incidents WHERE incident_id=?',(iid,)).fetchone()
        return self._dict(r) if r else None
    def notifications(self,iid):
        with self._connect() as c: rows=c.execute('''SELECT n.* FROM notifications n JOIN incident_notifications x ON x.notification_id=n.notification_id WHERE x.incident_id=? ORDER BY n.created_at DESC''',(iid,)).fetchall()
        return [self._dict(r) for r in rows]
    def transition(self,iid,status):
        col='acknowledged_at' if status=='acknowledged' else 'resolved_at'
        with self._connect() as c:
            cur=c.execute(f"UPDATE incidents SET status=?,{col}=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP WHERE incident_id=?",(status,iid))
            if cur.rowcount==0: raise KeyError(iid)
        return self.get(iid)
    @staticmethod
    def _dict(r):
        d=dict(r) if r else None
        if d:
            try:d['evidence']=json.loads(d.pop('evidence_json') or '{}')
            except:d['evidence']={}
        return d
