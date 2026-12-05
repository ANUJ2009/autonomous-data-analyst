from __future__ import annotations
import json, sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

class IncidentEscalationService:
    """Persistent SLA-aware escalation for open incidents.

    Policy is deterministic and configurable in code: severity establishes the
    base response window, while priority can shorten it. Escalation never claims
    causality; it only changes workflow urgency and records an audit event.
    """
    SLA_MINUTES = {"critical": 15, "warning": 30, "info": 120}

    def __init__(self, db_path: str | Path = "output/registry.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        from app.incidents.schema import ensure_incident_schema
        ensure_incident_schema(self.db_path)
    def _connect(self):
        from app.incidents.schema import connect
        return connect(self.db_path)

    @classmethod
    def _sla_minutes(cls, severity: str, priority_score: float) -> int:
        base = cls.SLA_MINUTES.get(str(severity).lower(), 120)
        if priority_score >= 80:
            return min(base, 10)
        if priority_score >= 55:
            return min(base, 20)
        return base

    @staticmethod
    def _parse_time(value: str | None) -> datetime | None:
        if not value:
            return None
        try:
            text = value.replace("Z", "+00:00")
            dt = datetime.fromisoformat(text)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except Exception:
            return None

    def _ensure_sla(self, row: sqlite3.Row) -> tuple[str, int]:
        sev = str(row["severity"] or "info").lower()
        score = float(row["priority_score"] or 0)
        mins = self._sla_minutes(sev, score)
        last_seen = self._parse_time(row["last_seen"])
        due = last_seen + timedelta(minutes=mins) if last_seen else datetime.now(timezone.utc) + timedelta(minutes=mins)
        owner = "executive" if sev == "critical" or score >= 80 else ("operations" if score >= 55 or sev == "warning" else "analytics")
        due_s = due.isoformat()
        with self._connect() as c:
            c.execute("UPDATE incidents SET sla_due_at=COALESCE(sla_due_at, ?), owner_queue=COALESCE(owner_queue, ?) WHERE incident_id=?", (due_s, owner, row["incident_id"]))
        return due_s, owner

    def evaluate(self, limit: int = 200) -> dict:
        now = datetime.now(timezone.utc)
        escalated = []
        with self._connect() as c:
            rows = c.execute("SELECT * FROM incidents WHERE status != 'resolved' ORDER BY last_seen ASC LIMIT ?", (max(1, min(int(limit), 500)),)).fetchall()
        for row in rows:
            due_s, owner = self._ensure_sla(row)
            due = self._parse_time(due_s)
            if not due or now < due:
                continue
            age_minutes = max(0.0, (now - (self._parse_time(row["last_seen"]) or now)).total_seconds() / 60.0)
            current = int(row["escalation_level"] or 0)
            sev = str(row["severity"] or "info").lower()
            score = float(row["priority_score"] or 0)
            base = self._sla_minutes(sev, score)
            target = 2 if age_minutes >= base * 2 else 1
            if current >= target:
                continue
            reason = f"SLA response window exceeded ({age_minutes:.1f} min elapsed; target {base} min)."
            escalation = self._record(row["incident_id"], current, target, reason, owner, {"age_minutes": round(age_minutes, 2), "sla_minutes": base, "severity": sev, "priority_score": score})
            escalated.append(escalation)
        return {"checked": len(rows), "escalated": escalated, "count": len(escalated)}

    def _record(self, incident_id: str, from_level: int, to_level: int, reason: str, owner: str, evidence: dict):
        eid = "esc_" + uuid4().hex[:12]
        with self._connect() as c:
            c.execute("UPDATE incidents SET escalation_level=?, owner_queue=?, escalated_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP WHERE incident_id=?", (to_level, owner, incident_id))
            c.execute("INSERT INTO incident_escalations(escalation_id,incident_id,from_level,to_level,reason,owner_queue,evidence_json) VALUES(?,?,?,?,?,?,?)", (eid, incident_id, from_level, to_level, reason, owner, json.dumps(evidence, default=str)))
            row = c.execute("SELECT * FROM incident_escalations WHERE escalation_id=?", (eid,)).fetchone()
        return self._dict(row)

    def list(self, incident_id: str | None = None, limit: int = 100):
        q = "SELECT * FROM incident_escalations"
        args = []
        if incident_id:
            q += " WHERE incident_id=?"
            args.append(incident_id)
        q += " ORDER BY created_at DESC LIMIT ?"
        args.append(max(1, min(int(limit), 500)))
        with self._connect() as c:
            rows = c.execute(q, args).fetchall()
        return [self._dict(r) for r in rows]

    @staticmethod
    def _dict(row):
        d = dict(row) if row else None
        if d:
            try: d["evidence"] = json.loads(d.pop("evidence_json") or "{}")
            except Exception: d["evidence"] = {}
        return d
