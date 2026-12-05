from __future__ import annotations
import json, sqlite3
from pathlib import Path
from typing import Any

from app.investigation.root_cause import investigate_change

class IncidentEvidenceService:
    """Attach run-scoped evidence, movement context and safe recommendations to incidents."""
    def __init__(self, db_path: str | Path = 'output/registry.db'):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        from app.incidents.schema import ensure_incident_schema
        ensure_incident_schema(self.db_path)
    def _connect(self):
        from app.incidents.schema import connect
        return connect(self.db_path)

    @staticmethod
    def _load_run(run_id: str) -> dict[str, Any] | None:
        path = Path('output') / 'runs' / str(run_id) / 'analysis_result.json'
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding='utf-8'))
        except Exception:
            return None

    @staticmethod
    def _load_df(run_id: str):
        import pandas as pd
        path = Path('output') / 'runs' / str(run_id) / 'dataset.csv'
        if not path.exists():
            return None
        try:
            return pd.read_csv(path)
        except Exception:
            return None

    @staticmethod
    def _changed_metrics(run: dict[str, Any]) -> list[dict[str, Any]]:
        comp = run.get('historical_comparison') or {}
        comparison = comp.get('comparison') or {}
        kpis = comparison.get('kpis') or {}
        rows = []
        for key, item in kpis.items():
            pct = item.get('percent_change')
            delta = item.get('delta')
            if pct is None or delta is None or abs(float(pct)) < 1e-12:
                continue
            rows.append({
                'metric': key,
                'label': item.get('label', key.title()),
                'previous': item.get('previous'),
                'current': item.get('current'),
                'delta': delta,
                'percent_change': pct,
            })
        rows.sort(key=lambda x: abs(float(x.get('percent_change') or 0)), reverse=True)
        return rows[:6]

    @staticmethod
    def _recommendations(run: dict[str, Any], changed: list[dict[str, Any]]) -> list[str]:
        recs = []
        for r in run.get('recommendations') or []:
            if isinstance(r, dict):
                text = r.get('recommendation') or r.get('text') or r.get('message')
            else:
                text = str(r)
            if text:
                recs.append(text)
        if recs:
            return recs[:4]
        if changed:
            top = changed[0]
            label = top.get('label') or str(top.get('metric') or 'the changed metric').replace('_', ' ').title()
            return [f"Inspect the underlying records and segments behind {label} before taking action."]
        return ["Review the underlying records and recent run evidence before taking action."]

    def _notification_changed_metrics(self, incident_id: str) -> list[dict[str, Any]]:
        with self._connect() as c:
            rows = c.execute('SELECT n.evidence_json FROM notifications n JOIN incident_notifications x ON x.notification_id=n.notification_id WHERE x.incident_id=? ORDER BY n.created_at DESC', (incident_id,)).fetchall()
        out=[]
        for row in rows:
            try:
                ev=json.loads(row['evidence_json'] or '{}')
            except Exception:
                ev={}
            for item in ev.get('changed_metrics', []) if isinstance(ev, dict) else []:
                if isinstance(item, dict): out.append(item)
        return out

    def enrich(self, incident_id: str) -> dict[str, Any] | None:
        with self._connect() as c:
            row = c.execute('SELECT * FROM incidents WHERE incident_id=?', (incident_id,)).fetchone()
        if not row:
            return None
        incident = dict(row)
        job_id = incident.get('job_id')
        run_id = None
        if job_id:
            with self._connect() as c:
                job = c.execute('SELECT last_run_id FROM monitor_jobs WHERE job_id=?', (job_id,)).fetchone()
            if job:
                run_id = job['last_run_id']

        run = self._load_run(run_id) if run_id else None
        evidence: dict[str, Any] = {
            'run_id': run_id,
            'available': bool(run),
            'changed_metrics': [],
            'business_health': None,
            'anomalies': [],
            'root_cause_investigation': None,
            'recommendations': [],
            'guardrail': 'Observed contribution and correlation do not prove causation.',
        }
        if run:
            changed = self._changed_metrics(run)
            if not changed:
                changed = self._notification_changed_metrics(incident_id)[:6]
            evidence['changed_metrics'] = changed
            evidence['business_health'] = run.get('business_health')
            evidence['anomalies'] = (run.get('anomalies') or {}).get('alerts', [])[:8]
            evidence['recommendations'] = self._recommendations(run, changed)
            df = self._load_df(run_id)
            if df is not None and changed:
                try:
                    metric = changed[0]['metric']
                    rc = investigate_change(df, f"why did {metric} change")
                    evidence['root_cause_investigation'] = rc.get('evidence')
                except Exception as exc:
                    evidence['root_cause_investigation'] = {'available': False, 'reason': str(exc)}

        base = {}
        try:
            base = json.loads(incident.get('evidence_json') or '{}')
        except Exception:
            base = {}
        if not evidence['changed_metrics']:
            evidence['changed_metrics'] = self._notification_changed_metrics(incident_id)[:6]
            evidence['recommendations'] = self._recommendations(run or {}, evidence['changed_metrics'])
        base['incident_context'] = evidence
        with self._connect() as c:
            c.execute('UPDATE incidents SET evidence_json=?, updated_at=CURRENT_TIMESTAMP WHERE incident_id=?',
                      (json.dumps(base, ensure_ascii=False, default=str), incident_id))
        incident['evidence'] = base
        return incident

    def enrich_all(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as c:
            rows = c.execute('SELECT incident_id FROM incidents ORDER BY last_seen DESC LIMIT ?', (max(1, min(int(limit), 500)),)).fetchall()
        return [x for x in (self.enrich(r['incident_id']) for r in rows) if x]
