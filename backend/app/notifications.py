from __future__ import annotations
import json, sqlite3
from pathlib import Path
from uuid import uuid4
from typing import Any

class NotificationService:
    """Persistent in-app notification/incident center for autonomous monitoring."""
    def __init__(self, db_path: str | Path = 'output/registry.db'):
        self.db_path = Path(db_path); self.db_path.parent.mkdir(parents=True, exist_ok=True); self._init_db()
    def _connect(self):
        c=sqlite3.connect(self.db_path, timeout=30); c.row_factory=sqlite3.Row; return c
    def _init_db(self):
        with self._connect() as c:
            c.execute('''CREATE TABLE IF NOT EXISTS notifications (
                notification_id TEXT PRIMARY KEY, job_id TEXT, event_id TEXT,
                severity TEXT NOT NULL, title TEXT NOT NULL, message TEXT NOT NULL,
                notification_type TEXT NOT NULL, evidence_json TEXT,
                priority_score REAL NOT NULL DEFAULT 0, priority_level TEXT NOT NULL DEFAULT 'low', escalation_level INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'new', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                acknowledged_at TEXT, resolved_at TEXT
            )''')
            c.execute('CREATE INDEX IF NOT EXISTS idx_notifications_status ON notifications(status, created_at DESC)')
            c.execute('CREATE INDEX IF NOT EXISTS idx_notifications_job ON notifications(job_id, created_at DESC)')
            cols={r[1] for r in c.execute('PRAGMA table_info(notifications)').fetchall()}
            if 'priority_score' not in cols: c.execute("ALTER TABLE notifications ADD COLUMN priority_score REAL NOT NULL DEFAULT 0")
            if 'priority_level' not in cols: c.execute("ALTER TABLE notifications ADD COLUMN priority_level TEXT NOT NULL DEFAULT 'low'")
            if 'escalation_level' not in cols: c.execute("ALTER TABLE notifications ADD COLUMN escalation_level INTEGER NOT NULL DEFAULT 0")
    def create(self, *, job_id=None, event_id=None, severity='info', title='', message='', notification_type='monitoring', evidence=None, dedupe_key=None):
        if dedupe_key:
            with self._connect() as c:
                row=c.execute("SELECT notification_id FROM notifications WHERE notification_type=? AND message=? AND status!='resolved' ORDER BY created_at DESC LIMIT 1",(notification_type,message)).fetchone()
                if row: return self.get(row['notification_id'])
        evidence=evidence or {}
        score, level, escalation = self._prioritize(severity, message, evidence, notification_type)
        nid='ntf_'+uuid4().hex[:12]
        with self._connect() as c:
            c.execute('INSERT INTO notifications(notification_id,job_id,event_id,severity,title,message,notification_type,evidence_json,priority_score,priority_level,escalation_level) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                      (nid,job_id,event_id,severity,title,message,notification_type,json.dumps(evidence,default=str),score,level,escalation))
        return self.get(nid)

    @staticmethod
    def _prioritize(severity, message, evidence, notification_type):
        base={'critical':80,'warning':55,'info':25}.get(str(severity).lower(),20)
        text=(str(message)+' '+str(notification_type)).lower()
        if any(k in text for k in ('failed','error','critical')): base += 10
        changed=evidence.get('changed_metrics',[]) if isinstance(evidence,dict) else []
        max_pct=0.0
        for item in changed if isinstance(changed,list) else []:
            try: max_pct=max(max_pct,abs(float(item.get('percent_change',0))))
            except Exception: pass
        score=min(100.0,base + min(15.0,max_pct/5.0))
        if score>=80: level='urgent'
        elif score>=55: level='high'
        elif score>=30: level='medium'
        else: level='low'
        escalation=2 if score>=80 else (1 if score>=55 else 0)
        return round(score,2), level, escalation

    def prioritized(self, status=None, job_id=None, limit=50):
        items=self.list(status=status, job_id=job_id, limit=limit)
        return sorted(items, key=lambda x:(float(x.get('priority_score',0)), x.get('created_at','')), reverse=True)

    def get(self, nid):
        with self._connect() as c: r=c.execute('SELECT * FROM notifications WHERE notification_id=?',(nid,)).fetchone()
        return self._dict(r) if r else None
    def list(self, status=None, job_id=None, limit=50):
        limit=max(1,min(int(limit),200)); clauses=[]; args=[]
        if status: clauses.append('status=?'); args.append(status)
        if job_id: clauses.append('job_id=?'); args.append(job_id)
        where=(' WHERE '+' AND '.join(clauses)) if clauses else ''
        args.append(limit)
        with self._connect() as c: rows=c.execute('SELECT * FROM notifications'+where+' ORDER BY created_at DESC LIMIT ?',args).fetchall()
        return [self._dict(r) for r in rows]
    def acknowledge(self,nid): return self._transition(nid,'acknowledged','acknowledged_at')
    def resolve(self,nid): return self._transition(nid,'resolved','resolved_at')
    def _transition(self,nid,status,col):
        with self._connect() as c:
            cur=c.execute(f"UPDATE notifications SET status=?,{col}=CURRENT_TIMESTAMP WHERE notification_id=? AND status!=?",(status,nid,status))
            if cur.rowcount==0: raise KeyError(nid)
        return self.get(nid)
    @staticmethod
    def _dict(r):
        if not r:return None
        d=dict(r)
        try:d['evidence']=json.loads(d.pop('evidence_json') or '{}')
        except:d['evidence']={}
        return d
