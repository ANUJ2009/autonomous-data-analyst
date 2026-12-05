from pathlib import Path
import tempfile

from app.actions.response_service import ResponsePlaybookService

with tempfile.TemporaryDirectory() as td:
    db = Path(td) / "registry.db"
    svc = ResponsePlaybookService(db)
    incident = {
        "incident_id": "inc_test56",
        "title": "Revenue changed",
        "severity": "critical",
        "priority_score": 90,
        "owner_queue": "operations",
        "evidence": {"incident_context": {"changed_metrics": ["revenue"]}},
    }

    plan = svc.create_plan(incident)
    assert plan["mode"] == "created"
    assert len(plan["actions"]) == 4
    assert all(a["status"] == "proposed" for a in plan["actions"])

    existing = svc.create_plan(incident)
    assert existing["mode"] == "existing"
    assert len(existing["actions"]) == 4

    first = plan["actions"][0]["action_id"]
    svc.transition(first, "approved", "test approval")
    assert svc.get(first)["status"] == "approved"
    svc.transition(first, "completed", "test completion")
    assert svc.get(first)["status"] == "completed"
    history = svc.audit(first)
    assert {(x["from_status"], x["to_status"]) for x in history} == {("proposed", "approved"), ("approved", "completed")}

    second = plan["actions"][1]["action_id"]
    svc.transition(second, "rejected", "test rejection")
    assert svc.get(second)["status"] == "rejected"

print("=== STEP 56 RESPONSE PLAYBOOK TEST: PASS ===")
print("Plan creation: PASS")
print("Approval gate: PASS")
print("Completion audit: PASS")
print("Rejection audit: PASS")
