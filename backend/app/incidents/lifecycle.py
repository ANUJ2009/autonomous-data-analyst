from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


class IncidentLifecycleService:
    """Automates evidence-backed incident lifecycle transitions.

    Rules:
      - open/acknowledged incidents stay active while any linked notification is active.
      - an incident is auto-resolved when every linked notification is resolved.
      - a newly active notification reopens a previously resolved incident.
      - every automatic transition is persisted as an audit event.
    """

    def __init__(self, db_path: str | Path = "output/registry.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        from app.incidents.schema import ensure_incident_schema
        ensure_incident_schema(self.db_path)
    def _connect(self):
        from app.incidents.schema import connect
        return connect(self.db_path)

    def _notification_state(self, incident_id: str):
        with self._connect() as c:
            rows = c.execute(
                """SELECT n.notification_id, n.status, n.created_at
                   FROM notifications n
                   JOIN incident_notifications x
                     ON x.notification_id=n.notification_id
                   WHERE x.incident_id=?""",
                (incident_id,),
            ).fetchall()
        active = [dict(r) for r in rows if str(r["status"] or "").lower() != "resolved"]
        return rows, active

    def reconcile(self, incident_id: str) -> dict | None:
        with self._connect() as c:
            row = c.execute(
                "SELECT * FROM incidents WHERE incident_id=?", (incident_id,)
            ).fetchone()
        if not row:
            return None

        current = str(row["status"] or "open").lower()
        rows, active = self._notification_state(incident_id)
        if not rows:
            return self._dict(row)

        target = current
        reason = None

        if not active and current != "resolved":
            target = "resolved"
            reason = "All linked monitoring notifications are resolved."
        elif active and current == "resolved":
            target = "open"
            reason = "A new active linked notification reopened the incident."

        if target != current:
            with self._connect() as c:
                if target == "resolved":
                    c.execute(
                        "UPDATE incidents SET status=?, resolved_at=CURRENT_TIMESTAMP, "
                        "updated_at=CURRENT_TIMESTAMP WHERE incident_id=?",
                        (target, incident_id),
                    )
                else:
                    c.execute(
                        "UPDATE incidents SET status=?, resolved_at=NULL, "
                        "updated_at=CURRENT_TIMESTAMP WHERE incident_id=?",
                        (target, incident_id),
                    )
                evidence = {
                    "linked_notifications": len(rows),
                    "active_notifications": len(active),
                }
                c.execute(
                    """INSERT INTO incident_lifecycle_events
                       (event_id, incident_id, from_status, to_status, reason, evidence_json)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        "ile_" + uuid4().hex[:12],
                        incident_id,
                        current,
                        target,
                        reason,
                        json.dumps(evidence),
                    ),
                )

        return self.get(incident_id)

    def reconcile_all(self, limit: int = 200) -> dict:
        with self._connect() as c:
            rows = c.execute(
                "SELECT incident_id FROM incidents "
                "ORDER BY last_seen DESC LIMIT ?",
                (max(1, min(int(limit), 500)),),
            ).fetchall()
        changed = []
        for r in rows:
            before = self.get(r["incident_id"])
            after = self.reconcile(r["incident_id"])
            if before and after and before.get("status") != after.get("status"):
                changed.append(
                    {
                        "incident_id": r["incident_id"],
                        "from_status": before.get("status"),
                        "to_status": after.get("status"),
                    }
                )
        return {"checked": len(rows), "changed": changed, "count": len(changed)}

    def get(self, incident_id: str):
        with self._connect() as c:
            row = c.execute(
                "SELECT * FROM incidents WHERE incident_id=?", (incident_id,)
            ).fetchone()
        return self._dict(row)

    def history(self, incident_id: str, limit: int = 100):
        with self._connect() as c:
            rows = c.execute(
                """SELECT * FROM incident_lifecycle_events
                   WHERE incident_id=?
                   ORDER BY created_at DESC LIMIT ?""",
                (incident_id, max(1, min(int(limit), 500))),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["evidence"] = json.loads(d.pop("evidence_json") or "{}")
            except Exception:
                d["evidence"] = {}
            out.append(d)
        return out

    @staticmethod
    def _dict(row):
        if not row:
            return None
        d = dict(row)
        try:
            d["evidence"] = json.loads(d.pop("evidence_json") or "{}")
        except Exception:
            d["evidence"] = {}
        return d
