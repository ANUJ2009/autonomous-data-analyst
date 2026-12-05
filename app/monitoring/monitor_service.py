from __future__ import annotations
import json, sqlite3, hashlib
from pathlib import Path
from typing import Any
from uuid import uuid4
from app.refresh.refresh_service import refresh_dataset
from app.connectors.connector_service import ConnectorService
from app.registry.source_registry import SourceRegistry
from app.notifications import NotificationService
from app.services.analysis_service import run_full_analysis

class MonitoringService:
    """Persistent monitoring for legacy local files and registered connectors."""
    def __init__(self, db_path: str | Path='output/registry.db'):
        self.db_path=Path(db_path); self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db(); self._migrate_db()
    def _connect(self):
        c=sqlite3.connect(self.db_path, timeout=30); c.row_factory=sqlite3.Row; return c
    def _init_db(self):
        with self._connect() as c:
            c.executescript('''CREATE TABLE IF NOT EXISTS monitor_jobs (
                job_id TEXT PRIMARY KEY, name TEXT NOT NULL, source_path TEXT,
                source_id TEXT, interval_seconds INTEGER NOT NULL DEFAULT 300,
                enabled INTEGER NOT NULL DEFAULT 1, last_mtime REAL, last_size INTEGER,
                last_run_id TEXT, last_checked_at TEXT, last_status TEXT,
                last_fingerprint TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE INDEX IF NOT EXISTS idx_monitor_jobs_enabled ON monitor_jobs(enabled);
            CREATE TABLE IF NOT EXISTS monitor_events (
                event_id TEXT PRIMARY KEY, job_id TEXT NOT NULL, event_type TEXT NOT NULL,
                status TEXT NOT NULL, message TEXT, previous_run_id TEXT, current_run_id TEXT,
                changed_metrics_json TEXT, new_alerts_json TEXT, resolved_alerts_json,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(job_id) REFERENCES monitor_jobs(job_id));
            CREATE INDEX IF NOT EXISTS idx_monitor_events_job ON monitor_events(job_id, created_at DESC);''')
    def _migrate_db(self):
        with self._connect() as c:
            cols={r[1] for r in c.execute('PRAGMA table_info(monitor_jobs)').fetchall()}
            if 'source_id' not in cols: c.execute('ALTER TABLE monitor_jobs ADD COLUMN source_id TEXT')
            if 'source_path' not in cols: c.execute('ALTER TABLE monitor_jobs ADD COLUMN source_path TEXT')
            if 'last_fingerprint' not in cols: c.execute('ALTER TABLE monitor_jobs ADD COLUMN last_fingerprint TEXT')
            # Never let a stale machine-local path from an older installation
            # continuously fail the background scheduler. Keep the job for audit
            # history, but pause it until the user configures a valid source.
            rows=c.execute("SELECT job_id, source_path FROM monitor_jobs WHERE enabled=1 AND source_path IS NOT NULL").fetchall()
            for row in rows:
                try:
                    if not Path(row['source_path']).is_file():
                        c.execute("UPDATE monitor_jobs SET enabled=0,last_status='source_missing',updated_at=CURRENT_TIMESTAMP WHERE job_id=?", (row['job_id'],))
                except Exception:
                    c.execute("UPDATE monitor_jobs SET enabled=0,last_status='source_invalid',updated_at=CURRENT_TIMESTAMP WHERE job_id=?", (row['job_id'],))
    def _registry(self): return SourceRegistry(self.db_path)
    @staticmethod
    def _validate_source(path):
        p=Path(path).expanduser()
        if p.exists() and p.is_dir(): raise ValueError(f'Source path is a folder, not a file: {p}. Select the actual .csv/.xlsx/.xls file.')
        if not p.is_file(): raise FileNotFoundError(f'Source file not found: {p}')
        if p.suffix.lower() not in {'.csv','.xlsx','.xls'}: raise ValueError('Monitoring source must be CSV or Excel (.xlsx/.xls).')
        return p.resolve()
    @staticmethod
    def _read_source(path): return __import__('pandas').read_csv(path) if path.suffix.lower()=='.csv' else __import__('pandas').read_excel(path)

    @staticmethod
    def _fingerprint(df):
        """Stable content/schema fingerprint used to detect connector changes."""
        import pandas as pd
        meta = {'columns': [str(c) for c in df.columns], 'dtypes': [str(t) for t in df.dtypes], 'rows': int(len(df))}
        h = hashlib.sha256(json.dumps(meta, sort_keys=True, default=str).encode('utf-8'))
        try:
            row_hash = pd.util.hash_pandas_object(df, index=True).values.tobytes()
            h.update(row_hash)
        except Exception:
            h.update(df.to_json(orient='split', date_format='iso', default_handler=str).encode('utf-8'))
        return h.hexdigest()
    def create_source_job(self, source_id, name=None, interval_seconds=300):
        source=self._registry().get(source_id)
        if not source or not source['enabled']: raise ValueError('Connector source not found or disabled.')
        try:
            df, _ = ConnectorService.load(source['config'])
        except Exception as exc:
            raise ValueError(f'Could not read connector source for monitoring baseline: {exc}') from exc
        if df.empty: raise ValueError('Connector source dataset has no rows.')
        fingerprint=self._fingerprint(df)
        baseline=run_full_analysis(df, run_id=uuid4().hex[:10], filename=source['name'])
        baseline_run_id=baseline.get('run_id')
        interval=max(60,min(int(interval_seconds),86400)); job_id='mon_'+uuid4().hex[:10]
        label=name.strip() if name and name.strip() else source['name']
        with self._connect() as c:
            c.execute('INSERT INTO monitor_jobs(job_id,name,source_id,interval_seconds,enabled,last_run_id,last_fingerprint,last_checked_at,last_status) VALUES(?,?,?,?,1,?,?,CURRENT_TIMESTAMP,?)',(job_id,label,source_id,interval,baseline_run_id,fingerprint,'baseline'))
        return self.get_job(job_id)
    def create_job(self, source_path, name=None, interval_seconds=300):
        path=self._validate_source(source_path); df=self._read_source(path)
        if df.empty: raise ValueError('Source dataset has no rows.')
        baseline=run_full_analysis(df, run_id=uuid4().hex[:10], filename=path.name)
        baseline_run_id=baseline.get('run_id'); interval=max(60,min(int(interval_seconds),86400)); job_id='mon_'+uuid4().hex[:10]; label=name.strip() if name and name.strip() else path.name; st=path.stat(); fingerprint=self._fingerprint(df)
        with self._connect() as c: c.execute('INSERT INTO monitor_jobs(job_id,name,source_path,interval_seconds,enabled,last_mtime,last_size,last_run_id,last_fingerprint,last_checked_at,last_status) VALUES(?,?,?,?,1,?,?,?,?,CURRENT_TIMESTAMP,?)',(job_id,label,str(path),interval,st.st_mtime,st.st_size,baseline_run_id,fingerprint,'baseline'))
        return self.get_job(job_id)
    def get_job(self, job_id):
        with self._connect() as c: r=c.execute('SELECT * FROM monitor_jobs WHERE job_id=?',(job_id,)).fetchone()
        return self._job_dict(r) if r else None
    def list_jobs(self):
        with self._connect() as c: rows=c.execute('SELECT * FROM monitor_jobs ORDER BY created_at DESC').fetchall()
        return [self._job_dict(r) for r in rows]
    def set_enabled(self, job_id, enabled):
        with self._connect() as c:
            cur=c.execute('UPDATE monitor_jobs SET enabled=?,updated_at=CURRENT_TIMESTAMP WHERE job_id=?',(1 if enabled else 0,job_id))
            if cur.rowcount==0: raise KeyError(job_id)
        return self.get_job(job_id)
    def check_job(self, job_id, force=False):
        job=self.get_job(job_id)
        if not job: raise KeyError(job_id)
        source=self._registry().get(job['source_id']) if job.get('source_id') else None
        if job.get('source_id') and not source: raise ValueError('Registered connector source no longer exists.')
        path=self._validate_source(job['source_path']) if job.get('source_path') else None; stat=path.stat() if path else None
        if not force and path:
            changed = (job['last_mtime'] is None or job['last_size'] is None or stat.st_mtime!=job['last_mtime'] or stat.st_size!=job['last_size'])
            if not changed:
                self._touch_check(job_id,'unchanged')
                return {'job_id':job_id,'status':'unchanged','changed':False,'message':'Source has not changed.'}
        try:
            if source: df,source_name=ConnectorService.load(source['config'])
            else: df,source_name=self._read_source(path),path.name
            if df.empty: raise ValueError('Source dataset has no rows.')
            fingerprint=self._fingerprint(df)
            if not force and job.get('last_fingerprint') and fingerprint == job['last_fingerprint']:
                self._touch_check(job_id,'unchanged')
                return {'job_id':job_id,'status':'unchanged','changed':False,'message':'Source content fingerprint is unchanged.','fingerprint':fingerprint}
            result=refresh_dataset(df,source_name,job.get('last_run_id')); refresh=result.get('refresh',{}); summary=refresh.get('summary',{})
            current=refresh.get('current_run_id') or result.get('run_id'); previous=refresh.get('previous_run_id') or job.get('last_run_id')
            self._update_after_run(job_id,stat.st_mtime if stat else None,stat.st_size if stat else None,current,'changed',fingerprint)
            new_alerts=summary.get('new_alerts',[])
            resolved_alerts=summary.get('resolved_alerts',[])
            event=self._record_event(job_id,'refresh','success',summary.get('message','Refresh completed.'),previous,current,summary.get('changed_metrics',[]),new_alerts,resolved_alerts)
            self._create_notifications(job_id,event,new_alerts,summary.get('changed_metrics',[]))
            return {'job_id':job_id,'status':'refreshed','changed':True,'event':event,'refresh':refresh,'fingerprint':fingerprint}
        except Exception as exc:
            self._update_after_run(job_id,stat.st_mtime if stat else None,stat.st_size if stat else None,job.get('last_run_id'),'error',job.get('last_fingerprint'))
            event=self._record_event(job_id,'error','failed',str(exc),job.get('last_run_id'),None,[],[],[])
            NotificationService().create(job_id=job_id,event_id=event['event_id'],severity='critical',title='Monitoring refresh failed',message=str(exc),notification_type='monitoring_error',evidence={'job_id':job_id})
            raise RuntimeError(f'Monitoring refresh failed: {exc}') from exc

    def _create_notifications(self, job_id, event, new_alerts, changed_metrics):
        ns=NotificationService()
        for alert in new_alerts[:20]:
            sev=str(alert.get('severity','info'))
            ns.create(job_id=job_id,event_id=event['event_id'],severity=sev,title=alert.get('title','New monitoring alert'),message=alert.get('message','A new alert was detected.'),notification_type='monitoring_alert',evidence=alert,dedupe_key=True)
        if changed_metrics and not new_alerts:
            top=changed_metrics[0]
            ns.create(job_id=job_id,event_id=event['event_id'],severity='info',title='Dataset changed',message=f"{top.get('metric','Metric')} changed by {top.get('percent_change','—')}% since the previous run.",notification_type='data_change',evidence={'changed_metrics':changed_metrics},dedupe_key=True)

    def due_jobs(self):
        with self._connect() as c: rows=c.execute("SELECT * FROM monitor_jobs WHERE enabled=1 AND (last_checked_at IS NULL OR (julianday('now')-julianday(last_checked_at))*86400>=interval_seconds) ORDER BY updated_at ASC").fetchall()
        return [self._job_dict(r) for r in rows]
    def list_events(self, job_id=None, limit=50):
        limit=max(1,min(int(limit),200)); q='SELECT * FROM monitor_events ORDER BY created_at DESC LIMIT ?'; args=[limit]
        if job_id: q='SELECT * FROM monitor_events WHERE job_id=? ORDER BY created_at DESC LIMIT ?'; args=[job_id,limit]
        with self._connect() as c: rows=c.execute(q,args).fetchall()
        return [self._event_dict(r) for r in rows]
    def _touch_check(self,j,s):
        with self._connect() as c: c.execute('UPDATE monitor_jobs SET last_checked_at=CURRENT_TIMESTAMP,last_status=?,updated_at=CURRENT_TIMESTAMP WHERE job_id=?',(s,j))
    def _update_after_run(self,j,m,size,run,status,fingerprint=None):
        with self._connect() as c: c.execute('UPDATE monitor_jobs SET last_mtime=?,last_size=?,last_run_id=?,last_checked_at=CURRENT_TIMESTAMP,last_status=?,last_fingerprint=?,updated_at=CURRENT_TIMESTAMP WHERE job_id=?',(m,size,run,status,fingerprint,j))
    def _record_event(self,j,typ,status,msg,prev,current,changed,new,resolved):
        eid='evt_'+uuid4().hex[:12]
        with self._connect() as c: c.execute('INSERT INTO monitor_events(event_id,job_id,event_type,status,message,previous_run_id,current_run_id,changed_metrics_json,new_alerts_json,resolved_alerts_json) VALUES(?,?,?,?,?,?,?,?,?,?)',(eid,j,typ,status,msg,prev,current,json.dumps(changed,default=str),json.dumps(new,default=str),json.dumps(resolved,default=str)))
        return self.get_event(eid)
    def get_event(self,eid):
        with self._connect() as c: r=c.execute('SELECT * FROM monitor_events WHERE event_id=?',(eid,)).fetchone()
        return self._event_dict(r) if r else None
    @staticmethod
    def _job_dict(row):
        d=dict(row); d['enabled']=bool(d['enabled']); d['source_kind']='connector' if d.get('source_id') else 'file'; return d
    @staticmethod
    def _event_dict(row):
        d=dict(row)
        for k in ('changed_metrics_json','new_alerts_json','resolved_alerts_json'):
            target=k.replace('_json','')
            try: d[target]=json.loads(d.pop(k) or '[]')
            except: d[target]=[]
        return d
