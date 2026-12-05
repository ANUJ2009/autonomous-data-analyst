from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.actions.feedback_service import ResponseFeedbackService


class ResponsePolicyLearningService:
    """Turn response-feedback evidence into governed policy recommendations.

    Recommendations are advisory. Approving one records operator governance
    evidence but deliberately does not mutate executable playbook policy.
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
            c.execute("""CREATE TABLE IF NOT EXISTS response_policy_recommendations (
                recommendation_id TEXT PRIMARY KEY,
                action_key TEXT NOT NULL,
                recommendation_type TEXT NOT NULL,
                title TEXT NOT NULL,
                rationale TEXT NOT NULL,
                evidence_json TEXT NOT NULL DEFAULT '{}',
                status TEXT NOT NULL DEFAULT 'proposed',
                operator TEXT,
                decision_note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                decided_at TEXT
            )""")
            c.execute("CREATE INDEX IF NOT EXISTS idx_response_policy_action ON response_policy_recommendations(action_key, created_at DESC)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_response_policy_status ON response_policy_recommendations(status, created_at DESC)")

    @staticmethod
    def _recommendation_for(row: dict) -> dict | None:
        count = int(row.get("feedback_count") or 0)
        verified_rate = float(row.get("verified_rate") or 0)
        avg_rating = row.get("average_rating")
        action_key = str(row.get("action_key") or "unknown")
        if count < 3:
            return None
        if verified_rate < 70:
            kind = "review"
            title = f"Review {action_key} effectiveness"
            rationale = (
                f"{action_key} has {count} feedback records with a {verified_rate:.1f}% "
                "verified rate. Consider reviewing its evidence quality, scope, and operator guidance before reuse."
            )
        elif verified_rate >= 90 and (avg_rating is None or float(avg_rating) >= 4.0):
            kind = "retain"
            title = f"Retain {action_key} as a strong candidate"
            rating_text = f" and average rating {float(avg_rating):.2f}" if avg_rating is not None else ""
            rationale = (
                f"{action_key} has {count} feedback records, {verified_rate:.1f}% verified outcomes"
                f"{rating_text}. Evidence supports retaining the current behavior as a governed candidate."
            )
        else:
            kind = "observe"
            title = f"Continue observing {action_key}"
            rationale = (
                f"{action_key} has {count} feedback records and a {verified_rate:.1f}% verified rate. "
                "The evidence is not strong enough for a policy change; collect more outcomes."
            )
        return {"recommendation_type": kind, "title": title, "rationale": rationale}

    def generate(self, limit: int = 500) -> dict:
        effectiveness = ResponseFeedbackService(self.db_path).effectiveness(limit)
        rows = []
        for item in effectiveness.get("by_action", []):
            rec = self._recommendation_for(item)
            if not rec:
                continue
            rows.append({**rec, "action_key": item.get("action_key"), "evidence": item})

        created = []
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as c:
            for item in rows:
                # Do not create duplicate open recommendations for the same action/type.
                existing = c.execute(
                    "SELECT recommendation_id FROM response_policy_recommendations "
                    "WHERE action_key=? AND recommendation_type=? AND status='proposed' "
                    "ORDER BY created_at DESC LIMIT 1",
                    (item["action_key"], item["recommendation_type"]),
                ).fetchone()
                if existing:
                    continue
                rid = "pol_" + uuid4().hex[:12]
                c.execute(
                    "INSERT INTO response_policy_recommendations "
                    "(recommendation_id,action_key,recommendation_type,title,rationale,evidence_json,status,created_at) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    (
                        rid,
                        item["action_key"],
                        item["recommendation_type"],
                        item["title"],
                        item["rationale"],
                        json.dumps(item["evidence"], ensure_ascii=False, default=str),
                        "proposed",
                        now,
                    ),
                )
                created.append(rid)
        return {"generated": len(created), "recommendations": self.list(limit), "guardrail": self.guardrail()}

    def list(self, limit: int = 100) -> list[dict]:
        with self._connect() as c:
            rows = c.execute(
                "SELECT * FROM response_policy_recommendations ORDER BY created_at DESC LIMIT ?",
                (max(1, min(int(limit), 500)),),
            ).fetchall()
        return [self._dict(r) for r in rows]

    def decide(self, recommendation_id: str, decision: str, operator: str = "operator", note: str = "") -> dict:
        decision = str(decision or "").lower().strip()
        mapping = {"approve": "approved", "reject": "rejected"}
        if decision not in mapping:
            raise ValueError("Decision must be 'approve' or 'reject'.")
        with self._connect() as c:
            row = c.execute(
                "SELECT * FROM response_policy_recommendations WHERE recommendation_id=?",
                (recommendation_id,),
            ).fetchone()
            if not row:
                raise KeyError(recommendation_id)
            if row["status"] != "proposed":
                raise ValueError("Only proposed recommendations can be decided.")
            c.execute(
                "UPDATE response_policy_recommendations SET status=?,operator=?,decision_note=?,decided_at=? WHERE recommendation_id=?",
                (mapping[decision], operator, str(note or ""), datetime.now(timezone.utc).isoformat(), recommendation_id),
            )
            updated = c.execute(
                "SELECT * FROM response_policy_recommendations WHERE recommendation_id=?",
                (recommendation_id,),
            ).fetchone()
        return self._dict(updated)

    def summary(self, limit: int = 500) -> dict:
        rows = self.list(limit)
        return {
            "total": len(rows),
            "proposed": sum(x["status"] == "proposed" for x in rows),
            "approved": sum(x["status"] == "approved" for x in rows),
            "rejected": sum(x["status"] == "rejected" for x in rows),
            "by_type": {
                key: sum(x["recommendation_type"] == key for x in rows)
                for key in ("retain", "observe", "review")
            },
            "guardrail": self.guardrail(),
        }

    @staticmethod
    def guardrail() -> str:
        return "Approved learning recommendations record governance evidence only; executable response policy is never auto-mutated."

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
