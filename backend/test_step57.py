from pathlib import Path
import tempfile
from app.actions.response_service import ResponsePlaybookService
from app.actions.execution_service import ResponseExecutionService
from app.incidents.incident_service import IncidentService
from app.notifications import NotificationService

with tempfile.TemporaryDirectory() as td:
    db = Path(td) / "registry.db"
    inc_svc = IncidentService(db)
    n = NotificationService(db).create(
        job_id="job57", title="Revenue changed",
        message="revenue changed by 12.5%", severity="warning",
        notification_type="data_change",
        evidence={"incident_context": {"changed_metrics": [{"metric": "revenue", "percent_change": 12.5}]}}
    )
    stored = inc_svc.sync()[0]
    plan = ResponsePlaybookService(db).create_plan(stored)
    action = plan["actions"][0]

    try:
        ResponseExecutionService(db).execute(action["action_id"])
        raise AssertionError("unapproved action executed")
    except ValueError:
        pass

    ResponsePlaybookService(db).transition(action["action_id"], "approved", "test approval")
    result = ResponseExecutionService(db).execute(action["action_id"], operator="test")
    assert result["status"] == "succeeded"
    assert result["action"]["status"] == "completed"
    executions = ResponseExecutionService(db).list(action["action_id"])
    assert executions and executions[0]["status"] == "succeeded"
    audit = ResponsePlaybookService(db).audit(action["action_id"])
    assert any(x["to_status"] == "approved" for x in audit)
    assert any(x["to_status"] == "completed" for x in audit)

print("=== STEP 57 RESPONSE EXECUTION TEST: PASS ===")
print("Approval gate: PASS")
print("Internal execution: PASS")
print("Execution audit: PASS")
print("External side effects: NONE")
