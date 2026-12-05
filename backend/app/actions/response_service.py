from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from uuid import uuid4


class ResponsePlaybookService:
    """Create evidence-backed response plans without executing external side effects.

    Actions are proposed first. Approval/rejection/completion is explicit and audited.
    """

    def __init__(self, db_path: str | Path = "output/registry.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        from app.incidents.schema import ensure_incident_schema
        ensure_incident_schema(self.db_path)
    def _connect(self):
        from app.incidents.schema import connect
        return connect(self.db_path)

    @staticmethod
    def _rank(severity: str) -> int:
        return {"critical": 3, "high": 2, "warning": 1, "medium": 1, "low": 0, "info": 0}.get(
            str(severity).lower(), 0
        )

    def _templates(self, incident: dict) -> list[dict]:
        severity = str(incident.get("severity") or "info").lower()
        title = str(incident.get("title") or "Monitoring incident")
        owner = str(incident.get("owner_queue") or "operations")
        evidence = incident.get("evidence") or {}
        common = {
            "incident_id": incident.get("incident_id"),
            "severity": severity,
            "priority_score": incident.get("priority_score"),
            "incident_title": title,
        }

        actions = [
            {
                "action_key": "inspect_evidence",
                "title": "Inspect incident evidence",
                "description": "Review linked notifications, changed metrics, and underlying records before taking action.",
                "priority": "high" if self._rank(severity) >= 2 else "medium",
            },
            {
                "action_key": "validate_source_change",
                "title": "Validate the source change",
                "description": "Confirm the latest dataset snapshot, schema, and version change are expected.",
                "priority": "high" if self._rank(severity) >= 3 else "medium",
            },
            {
                "action_key": "review_business_impact",
                "title": "Review business impact",
                "description": "Compare KPI movement, business health, and strongest observed segments to decide next steps.",
                "priority": "medium",
            },
        ]
        if self._rank(severity) >= 3:
            actions.append(
                {
                    "action_key": "escalate_owner",
                    "title": "Escalate to incident owner",
                    "description": "Route the incident to the assigned SLA owner for an explicit operational decision.",
                    "priority": "critical",
                }
            )

        for a in actions:
            a["owner_queue"] = owner
            a["evidence"] = common | {
                "available_evidence_keys": sorted(str(k) for k in evidence.keys())
            }
        return actions

    def create_plan(self, incident: dict) -> dict:
        if not incident or not incident.get("incident_id"):
            raise ValueError("A valid incident is required.")
        incident_id = str(incident["incident_id"])
        with self._connect() as c:
            existing = c.execute(
                "SELECT * FROM response_actions WHERE incident_id=? AND status NOT IN ('rejected','completed') "
                "ORDER BY created_at DESC",
                (incident_id,),
            ).fetchall()
            if existing:
                return {
                    "incident_id": incident_id,
                    "mode": "existing",
                    "actions": [self._dict(r) for r in existing],
                }

            created = []
            for item in self._templates(incident):
                aid = "act_" + uuid4().hex[:12]
                c.execute(
                    """INSERT INTO response_actions
                    (action_id, incident_id, action_key, title, description, priority, status,
                     owner_queue, evidence_json)
                    VALUES (?, ?, ?, ?, ?, ?, 'proposed', ?, ?)""",
                    (
                        aid,
                        incident_id,
                        item["action_key"],
                        item["title"],
                        item["description"],
                        item["priority"],
                        item["owner_queue"],
                        json.dumps(item["evidence"]),
                    ),
                )
                created.append(aid)
        return {"incident_id": incident_id, "mode": "created", "actions": self.list(incident_id)}

    def list(self, incident_id: str | None = None, limit: int = 100) -> list[dict]:
        q = "SELECT * FROM response_actions"
        args = []
        if incident_id:
            q += " WHERE incident_id=?"
            args.append(incident_id)
        q += " ORDER BY created_at DESC LIMIT ?"
        args.append(max(1, min(int(limit), 500)))
        with self._connect() as c:
            rows = c.execute(q, args).fetchall()
        return [self._dict(r) for r in rows]

    def get(self, action_id: str):
        with self._connect() as c:
            row = c.execute(
                "SELECT * FROM response_actions WHERE action_id=?", (action_id,)
            ).fetchone()
        return self._dict(row) if row else None

    def transition(self, action_id: str, target: str, reason: str) -> dict:
        allowed = {
            "proposed": {"approved", "rejected"},
            "approved": {"completed", "rejected"},
            "rejected": set(),
            "completed": set(),
        }
        item = self.get(action_id)
        if not item:
            raise KeyError(action_id)
        current = str(item["status"])
        target = str(target)
        if target not in allowed.get(current, set()):
            raise ValueError(f"Invalid response action transition: {current} -> {target}")
        with self._connect() as c:
            c.execute(
                "UPDATE response_actions SET status=?, updated_at=CURRENT_TIMESTAMP WHERE action_id=?",
                (target, action_id),
            )
            c.execute(
                """INSERT INTO response_action_audit
                (audit_id, action_id, from_status, to_status, reason)
                VALUES (?, ?, ?, ?, ?)""",
                ("raa_" + uuid4().hex[:12], action_id, current, target, reason),
            )
        return self.get(action_id)

    def audit(self, action_id: str, limit: int = 100) -> list[dict]:
        with self._connect() as c:
            rows = c.execute(
                """SELECT * FROM response_action_audit
                   WHERE action_id=? ORDER BY created_at DESC LIMIT ?""",
                (action_id, max(1, min(int(limit), 500))),
            ).fetchall()
        return [dict(r) for r in rows]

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
