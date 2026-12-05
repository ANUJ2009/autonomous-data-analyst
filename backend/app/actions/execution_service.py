from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.actions.response_service import ResponsePlaybookService
from app.incidents.incident_service import IncidentService


class ResponseExecutionService:
    """Execute only explicitly approved response actions.

    Execution is deliberately limited to internal, auditable operations. No
    email, webhook, shell command, credential use, or external side effect is
    performed by this service.
    """

    def __init__(self, db_path: str | Path = "output/registry.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        from app.incidents.schema import ensure_incident_schema
        ensure_incident_schema(self.db_path)
        self._ensure_schema()

    def _connect(self):
        from app.incidents.schema import connect
        return connect(self.db_path)

    def _ensure_schema(self):
        with self._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS response_executions (
                execution_id TEXT PRIMARY KEY,
                action_id TEXT NOT NULL,
                incident_id TEXT NOT NULL,
                action_key TEXT NOT NULL,
                status TEXT NOT NULL,
                result_json TEXT NOT NULL DEFAULT '{}',
                started_at TEXT NOT NULL,
                completed_at TEXT,
                error TEXT
            )""")
            c.execute("CREATE INDEX IF NOT EXISTS idx_response_exec_action ON response_executions(action_id, started_at DESC)")

    def _latest(self, action_id: str):
        with self._connect() as c:
            row = c.execute(
                "SELECT * FROM response_executions WHERE action_id=? ORDER BY started_at DESC LIMIT 1",
                (action_id,),
            ).fetchone()
        return self._dict(row) if row else None

    def list(self, action_id: str | None = None, limit: int = 100):
        q = "SELECT * FROM response_executions"
        args = []
        if action_id:
            q += " WHERE action_id=?"
            args.append(action_id)
        q += " ORDER BY started_at DESC LIMIT ?"
        args.append(max(1, min(int(limit), 500)))
        with self._connect() as c:
            rows = c.execute(q, args).fetchall()
        return [self._dict(r) for r in rows]

    def _execute_internal(self, action: dict, incident: dict | None) -> dict:
        key = str(action.get("action_key") or "")
        evidence = action.get("evidence") or {}
        incident = incident or {}

        if key == "inspect_evidence":
            return {
                "operation": "inspect_evidence",
                "result": "Evidence snapshot prepared for operator review.",
                "incident_id": incident.get("incident_id"),
                "evidence_keys": sorted(str(k) for k in (incident.get("evidence") or {}).keys()),
                "linked_notifications": int(incident.get("notification_count") or 0),
            }
        if key == "validate_source_change":
            context = (incident.get("evidence") or {}).get("incident_context") or {}
            return {
                "operation": "validate_source_change",
                "result": "Latest available source/version context validated for internal review.",
                "run_id": context.get("run_id"),
                "changed_metrics": context.get("changed_metrics") or [],
                "source_path": context.get("source_path"),
                "guardrail": context.get("guardrail") or "Validation is observational; it does not approve a business change.",
            }
        if key == "review_business_impact":
            context = (incident.get("evidence") or {}).get("incident_context") or {}
            return {
                "operation": "review_business_impact",
                "result": "Business impact summary prepared from persisted evidence.",
                "business_health": context.get("business_health"),
                "changed_metrics": context.get("changed_metrics") or [],
                "strongest_observed_segment": context.get("root_cause_investigation", {}).get("strongest_observed_segment"),
                "guardrail": "Observed movement does not establish causation.",
            }
        if key == "escalate_owner":
            owner = str(action.get("owner_queue") or "operations")
            with self._connect() as c:
                c.execute(
                    "UPDATE incidents SET owner_queue=?, updated_at=CURRENT_TIMESTAMP WHERE incident_id=?",
                    (owner, incident.get("incident_id")),
                )
            return {
                "operation": "escalate_owner",
                "result": "Incident owner queue updated internally.",
                "owner_queue": owner,
                "external_side_effect": False,
            }
        raise ValueError(f"Unsupported response action: {key}")

    def execute(self, action_id: str, operator: str = "operator") -> dict:
        playbook = ResponsePlaybookService(self.db_path)
        action = playbook.get(action_id)
        if not action:
            raise KeyError(action_id)
        if action["status"] != "approved":
            raise ValueError("Response action must be explicitly approved before execution.")

        incident = IncidentService(self.db_path).get(action["incident_id"])
        execution_id = "exec_" + uuid4().hex[:12]
        started = datetime.now(timezone.utc).isoformat()
        with self._connect() as c:
            c.execute(
                "INSERT INTO response_executions(execution_id,action_id,incident_id,action_key,status,started_at) VALUES(?,?,?,?,?,?)",
                (execution_id, action_id, action["incident_id"], action["action_key"], "running", started),
            )

        try:
            result = self._execute_internal(action, incident)
            completed = datetime.now(timezone.utc).isoformat()
            with self._connect() as c:
                c.execute(
                    "UPDATE response_executions SET status='succeeded',result_json=?,completed_at=? WHERE execution_id=?",
                    (json.dumps({"operator": operator, **result}, default=str), completed, execution_id),
                )
            completed_action = playbook.transition(
                action_id,
                "completed",
                f"Approved action executed successfully by {operator}.",
            )
            return {"execution_id": execution_id, "status": "succeeded", "action": completed_action, "result": result}
        except Exception as exc:
            with self._connect() as c:
                c.execute(
                    "UPDATE response_executions SET status='failed',error=?,completed_at=? WHERE execution_id=?",
                    (str(exc), datetime.now(timezone.utc).isoformat(), execution_id),
                )
            raise

    @staticmethod
    def _dict(row):
        if not row:
            return None
        d = dict(row)
        try:
            d["result"] = json.loads(d.pop("result_json") or "{}")
        except Exception:
            d["result"] = {}
        return d
