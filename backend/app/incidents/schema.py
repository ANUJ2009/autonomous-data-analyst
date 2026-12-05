from __future__ import annotations
import sqlite3
from pathlib import Path


def connect(db_path: str | Path):
    p = Path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(p, timeout=30)
    c.row_factory = sqlite3.Row
    return c


def ensure_incident_schema(db_path: str | Path = 'output/registry.db') -> None:
    """Idempotently bootstrap/migrate every table used by incident workflows.

    Incident pages are read-only from the user's perspective, but they execute
    correlation/enrichment/escalation on demand. A partial/old registry DB must
    therefore never make those GET endpoints fail with a raw 500 response.
    """
    with connect(db_path) as c:
        # Dependency tables. monitor_jobs is read by evidence enrichment.
        c.executescript('''
        CREATE TABLE IF NOT EXISTS notifications (
            notification_id TEXT PRIMARY KEY, job_id TEXT, event_id TEXT,
            severity TEXT NOT NULL, title TEXT NOT NULL, message TEXT NOT NULL,
            notification_type TEXT NOT NULL, evidence_json TEXT,
            priority_score REAL NOT NULL DEFAULT 0,
            priority_level TEXT NOT NULL DEFAULT 'low',
            escalation_level INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'new',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            acknowledged_at TEXT, resolved_at TEXT
        );
        CREATE TABLE IF NOT EXISTS monitor_jobs (
            job_id TEXT PRIMARY KEY, name TEXT NOT NULL, source_path TEXT,
            source_id TEXT, interval_seconds INTEGER NOT NULL DEFAULT 300,
            enabled INTEGER NOT NULL DEFAULT 1, last_mtime REAL, last_size INTEGER,
            last_run_id TEXT, last_checked_at TEXT, last_status TEXT,
            last_fingerprint TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS incidents (
            incident_id TEXT PRIMARY KEY, incident_key TEXT NOT NULL UNIQUE,
            job_id TEXT, title TEXT NOT NULL, severity TEXT NOT NULL,
            priority_score REAL NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'open',
            notification_count INTEGER NOT NULL DEFAULT 0, first_seen TEXT NOT NULL,
            last_seen TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '',
            evidence_json TEXT NOT NULL DEFAULT '{}', acknowledged_at TEXT,
            resolved_at TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS incident_notifications (
            incident_id TEXT NOT NULL, notification_id TEXT NOT NULL,
            PRIMARY KEY(incident_id, notification_id)
        );
        CREATE TABLE IF NOT EXISTS incident_lifecycle_events (
            event_id TEXT PRIMARY KEY, incident_id TEXT NOT NULL,
            from_status TEXT, to_status TEXT NOT NULL, reason TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            evidence_json TEXT NOT NULL DEFAULT '{}'
        );
        CREATE TABLE IF NOT EXISTS incident_escalations (
            escalation_id TEXT PRIMARY KEY, incident_id TEXT NOT NULL,
            from_level INTEGER NOT NULL, to_level INTEGER NOT NULL,
            reason TEXT NOT NULL, owner_queue TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            evidence_json TEXT NOT NULL DEFAULT '{}'
        );
        CREATE TABLE IF NOT EXISTS response_actions (
            action_id TEXT PRIMARY KEY, incident_id TEXT NOT NULL,
            action_key TEXT NOT NULL, title TEXT NOT NULL,
            description TEXT NOT NULL, priority TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'proposed',
            owner_queue TEXT NOT NULL DEFAULT 'operations',
            evidence_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS response_action_audit (
            audit_id TEXT PRIMARY KEY, action_id TEXT NOT NULL,
            from_status TEXT, to_status TEXT NOT NULL, reason TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        ''')

        # Lightweight migrations for databases created by earlier steps.
        migrations = {
            'notifications': {
                'event_id': 'TEXT', 'evidence_json': 'TEXT',
                'priority_score': 'REAL NOT NULL DEFAULT 0',
                'priority_level': "TEXT NOT NULL DEFAULT 'low'",
                'escalation_level': 'INTEGER NOT NULL DEFAULT 0',
                'acknowledged_at': 'TEXT', 'resolved_at': 'TEXT',
            },
            'monitor_jobs': {
                'source_path': 'TEXT', 'source_id': 'TEXT',
                'last_fingerprint': 'TEXT', 'last_mtime': 'REAL', 'last_size': 'INTEGER',
                'last_run_id': 'TEXT', 'last_checked_at': 'TEXT', 'last_status': 'TEXT',
                'created_at': "TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP",
                'updated_at': "TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP",
            },
            'incidents': {
                'job_id': 'TEXT', 'priority_score': 'REAL NOT NULL DEFAULT 0',
                'status': "TEXT NOT NULL DEFAULT 'open'",
                'notification_count': 'INTEGER NOT NULL DEFAULT 0',
                'first_seen': "TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP",
                'last_seen': "TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP",
                'summary': "TEXT NOT NULL DEFAULT ''",
                'evidence_json': "TEXT NOT NULL DEFAULT '{}'",
                'acknowledged_at': 'TEXT', 'resolved_at': 'TEXT',
                'created_at': "TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP",
                'updated_at': "TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP",
                'escalation_level': 'INTEGER NOT NULL DEFAULT 0',
                'sla_due_at': 'TEXT', 'owner_queue': 'TEXT', 'escalated_at': 'TEXT',
            },
            'response_actions': {
                'incident_id': 'TEXT', 'action_key': 'TEXT', 'title': 'TEXT',
                'description': 'TEXT', 'priority': 'TEXT',
                'status': "TEXT NOT NULL DEFAULT 'proposed'",
                'owner_queue': "TEXT NOT NULL DEFAULT 'operations'",
                'evidence_json': "TEXT NOT NULL DEFAULT '{}'",
                'created_at': "TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP",
                'updated_at': "TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP",
            },
        }
        for table, cols in migrations.items():
            existing = {row[1] for row in c.execute(f'PRAGMA table_info({table})').fetchall()}
            for name, ddl in cols.items():
                if name not in existing:
                    c.execute(f'ALTER TABLE {table} ADD COLUMN {name} {ddl}')

        c.executescript('''
        CREATE INDEX IF NOT EXISTS idx_notifications_status ON notifications(status, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_notifications_job ON notifications(job_id, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_incidents_status ON incidents(status, last_seen DESC);
        CREATE INDEX IF NOT EXISTS idx_incidents_job ON incidents(job_id, last_seen DESC);
        CREATE INDEX IF NOT EXISTS idx_incident_lifecycle_incident ON incident_lifecycle_events(incident_id, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_incident_escalations_incident ON incident_escalations(incident_id, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_response_actions_incident ON response_actions(incident_id, created_at DESC);
        CREATE TABLE IF NOT EXISTS response_policy_recommendations (
            recommendation_id TEXT PRIMARY KEY, action_key TEXT NOT NULL,
            recommendation_type TEXT NOT NULL, title TEXT NOT NULL, rationale TEXT NOT NULL,
            evidence_json TEXT NOT NULL DEFAULT '{}', status TEXT NOT NULL DEFAULT 'proposed',
            operator TEXT, decision_note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, decided_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_response_policy_action ON response_policy_recommendations(action_key, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_response_policy_status ON response_policy_recommendations(status, created_at DESC);
        ''')
