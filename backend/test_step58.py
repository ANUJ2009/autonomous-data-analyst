from pathlib import Path
import tempfile

from app.actions.response_service import ResponsePlaybookService
from app.actions.execution_service import ResponseExecutionService
from app.actions.feedback_service import ResponseFeedbackService

with tempfile.TemporaryDirectory() as td:
    db = Path(td) / "registry.db"
    incident = {
        "incident_id": "inc_test58", "title": "Revenue changed", "severity": "warning",
        "priority_score": 55, "owner_queue": "operations",
        "evidence": {"incident_context": {"changed_metrics": ["revenue"]}},
    }
    plan = ResponsePlaybookService(db).create_plan(incident)
    aid = plan["actions"][0]["action_id"]
    ResponsePlaybookService(db).transition(aid, "approved", "test approval")
    result = ResponseExecutionService(db).execute(aid, "test_operator")
    assert result["status"] == "succeeded"
    assert result["action"]["status"] == "completed"

    fb = ResponseFeedbackService(db)
    row = fb.submit(aid, "verified", "test_operator", 5, "Evidence reviewed and outcome confirmed.")
    assert row["outcome"] == "verified"
    assert row["rating"] == 5
    assert fb.summary()["verified"] == 1

    try:
        fb.submit(aid, "bad_outcome")
        raise AssertionError("invalid outcome accepted")
    except ValueError:
        pass

print("=== STEP 58 RESPONSE FEEDBACK TEST: PASS ===")
print("Completed action feedback: PASS")
print("Persistent learning evidence: PASS")
print("Invalid outcome guardrail: PASS")
print("External side effects: NONE")
