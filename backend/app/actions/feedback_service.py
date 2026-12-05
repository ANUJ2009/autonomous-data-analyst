from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.actions.response_service import ResponsePlaybookService


class ResponseFeedbackService:
    """Persist operator feedback on completed response actions.

    Feedback is advisory learning evidence. It never changes an action back to
    an executable state and never triggers an external side effect.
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
            c.execute("""CREATE TABLE IF NOT EXISTS response_feedback (
                feedback_id TEXT PRIMARY KEY,
                action_id TEXT NOT NULL,
                incident_id TEXT NOT NULL,
                outcome TEXT NOT NULL,
                rating INTEGER,
                note TEXT NOT NULL DEFAULT '',
                operator TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""")
            c.execute("CREATE INDEX IF NOT EXISTS idx_response_feedback_action ON response_feedback(action_id, created_at DESC)")

    def submit(self, action_id: str, outcome: str, operator: str = "operator", rating: int | None = None, note: str = "") -> dict:
        action = ResponsePlaybookService(self.db_path).get(action_id)
        if not action:
            raise KeyError(action_id)
        if action["status"] != "completed":
            raise ValueError("Feedback can only be recorded for a completed response action.")
        outcome = str(outcome or "").lower().strip()
        if outcome not in {"verified", "needs_review"}:
            raise ValueError("Outcome must be 'verified' or 'needs_review'.")
        if rating is not None:
            rating = int(rating)
            if rating < 1 or rating > 5:
                raise ValueError("Rating must be between 1 and 5.")
        feedback_id = "fb_" + uuid4().hex[:12]
        created = datetime.now(timezone.utc).isoformat()
        with self._connect() as c:
            c.execute(
                "INSERT INTO response_feedback(feedback_id,action_id,incident_id,outcome,rating,note,operator,created_at) VALUES(?,?,?,?,?,?,?,?)",
                (feedback_id, action_id, action["incident_id"], outcome, rating, str(note or ""), operator, created),
            )
        return self.get(feedback_id)

    def get(self, feedback_id: str) -> dict | None:
        with self._connect() as c:
            row = c.execute("SELECT * FROM response_feedback WHERE feedback_id=?", (feedback_id,)).fetchone()
        return self._dict(row) if row else None

    def list(self, action_id: str | None = None, limit: int = 100) -> list[dict]:
        q = "SELECT * FROM response_feedback"
        args = []
        if action_id:
            q += " WHERE action_id=?"
            args.append(action_id)
        q += " ORDER BY created_at DESC LIMIT ?"
        args.append(max(1, min(int(limit), 500)))
        with self._connect() as c:
            rows = c.execute(q, args).fetchall()
        return [self._dict(r) for r in rows]

    def effectiveness(self, limit: int = 500) -> dict:
        """Aggregate post-execution feedback into auditable playbook effectiveness signals.

        This is descriptive learning evidence only: it never changes playbook policy,
        action status, or triggers execution.
        """
        rows = self.list(limit=limit)
        if not rows:
            return {"total_feedback": 0, "verified_rate": None, "average_rating": None, "by_action": []}
        from collections import defaultdict
        grouped = defaultdict(list)
        for row in rows:
            try:
                action = ResponsePlaybookService(self.db_path).get(row["action_id"])
            except Exception:
                action = None
            key = (action or {}).get("action_key") or "unknown"
            grouped[key].append(row)
        rated = [r["rating"] for r in rows if r.get("rating") is not None]
        by_action = []
        for key, items in grouped.items():
            ratings = [r["rating"] for r in items if r.get("rating") is not None]
            verified = sum(r["outcome"] == "verified" for r in items)
            by_action.append({
                "action_key": key,
                "feedback_count": len(items),
                "verified": verified,
                "needs_review": len(items) - verified,
                "verified_rate": round(verified / len(items) * 100, 1),
                "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
            })
        by_action.sort(key=lambda x: (-x["feedback_count"], -x["verified_rate"], x["action_key"]))
        return {
            "total_feedback": len(rows),
            "verified_rate": round(sum(r["outcome"] == "verified" for r in rows) / len(rows) * 100, 1),
            "average_rating": round(sum(rated) / len(rated), 2) if rated else None,
            "by_action": by_action,
            "learning_policy": "Descriptive evidence only; operator approval remains required for response actions.",
        }

    def summary(self, limit: int = 500) -> dict:
        rows = self.list(limit=limit)
        verified = sum(x["outcome"] == "verified" for x in rows)
        review = sum(x["outcome"] == "needs_review" for x in rows)
        rated = [x["rating"] for x in rows if x.get("rating") is not None]
        return {
            "total": len(rows),
            "verified": verified,
            "needs_review": review,
            "average_rating": round(sum(rated) / len(rated), 2) if rated else None,
            "latest": rows[:10],
        }

    @staticmethod
    def _dict(row):
        return dict(row) if row else None
