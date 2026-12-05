import sqlite3
from pathlib import Path
from app.incidents.lifecycle import IncidentLifecycleService

p = Path("output/step55_test.db")
if p.exists():
    p.unlink()

with sqlite3.connect(p) as c:
    c.executescript("""
    CREATE TABLE incidents (
        incident_id TEXT PRIMARY KEY, incident_key TEXT NOT NULL UNIQUE,
        job_id TEXT, title TEXT NOT NULL, severity TEXT NOT NULL,
        priority_score REAL NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'open',
        notification_count INTEGER NOT NULL DEFAULT 0, first_seen TEXT NOT NULL,
        last_seen TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '',
        evidence_json TEXT NOT NULL DEFAULT '{}', acknowledged_at TEXT,
        resolved_at TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE notifications (
        notification_id TEXT PRIMARY KEY, job_id TEXT, title TEXT, message TEXT,
        severity TEXT, priority_score REAL, status TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE incident_notifications (
        incident_id TEXT NOT NULL, notification_id TEXT NOT NULL,
        PRIMARY KEY(incident_id, notification_id)
    );
    """)

    c.execute("""INSERT INTO incidents
        (incident_id,incident_key,job_id,title,severity,priority_score,status,
         notification_count,first_seen,last_seen,summary,evidence_json)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        ("inc_step55","key_step55","job55","Lifecycle test","warning",57.5,"open",
         1,"2026-09-13T21:00:00+00:00","2026-09-13T21:00:00+00:00","test","{}"))
    c.execute("""INSERT INTO notifications
        (notification_id,job_id,title,message,severity,priority_score,status,created_at)
        VALUES (?,?,?,?,?,?,?,?)""",
        ("n55","job55","Dataset changed","Revenue changed","warning",57.5,"resolved",
         "2026-09-13T21:00:00+00:00"))
    c.execute("INSERT INTO incident_notifications VALUES (?,?)",("inc_step55","n55"))

svc = IncidentLifecycleService(p)
r = svc.reconcile("inc_step55")
assert r["status"] == "resolved", r

with sqlite3.connect(p) as c:
    c.execute("UPDATE notifications SET status='new' WHERE notification_id='n55'")

r2 = svc.reconcile("inc_step55")
assert r2["status"] == "open", r2

history = svc.history("inc_step55")
assert len(history) == 2, history
assert {h["to_status"] for h in history} == {"open", "resolved"}
assert {h["from_status"] for h in history} == {"open", "resolved"}

print("=== STEP 55 INCIDENT LIFECYCLE TEST: PASS ===")
print("Transitions:", len(history))
print("Auto-resolve: PASS")
print("Auto-reopen: PASS")
