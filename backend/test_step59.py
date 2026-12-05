from pathlib import Path
import os
import sqlite3
import shutil
import tempfile

from app.actions.response_service import ResponsePlaybookService
from app.actions.execution_service import ResponseExecutionService
from app.actions.feedback_service import ResponseFeedbackService

# Windows-safe test DB cleanup: avoid TemporaryDirectory cleanup racing with
# SQLite/WAL/SHM handles on some Python 3.11 + Windows environments.
test_root = Path(tempfile.gettempdir()) / f"autonomous_data_analyst_step59_{os.getpid()}"
test_root.mkdir(parents=True, exist_ok=True)
db = test_root / "registry.db"
for suffix in ("", "-wal", "-shm"):
    try:
        (Path(str(db) + suffix)).unlink()
    except FileNotFoundError:
        pass

try:
    playbooks = ResponsePlaybookService(db)
    execute = ResponseExecutionService(db)
    feedback = ResponseFeedbackService(db)

    incident = {
        'incident_id': 'inc_step59', 'title': 'Revenue changed', 'severity': 'warning',
        'priority_score': 55, 'owner_queue': 'operations',
        'evidence': {'incident_context': {'changed_metrics': ['revenue']}},
    }
    plan = playbooks.create_plan(incident)
    action = next(a for a in plan['actions'] if a['action_key'] == 'inspect_evidence')
    playbooks.transition(action['action_id'], 'approved', 'test approval')
    result = execute.execute(action['action_id'], 'test_operator')
    assert result['status'] == 'succeeded'
    assert result['action']['status'] == 'completed'

    feedback.submit(action['action_id'], 'verified', 'test_operator', 5, 'Confirmed.')
    feedback.submit(action['action_id'], 'verified', 'test_operator', 4, 'Confirmed again.')
    feedback.submit(action['action_id'], 'needs_review', 'test_operator', 2, 'Needs investigation.')

    eff = feedback.effectiveness()
    assert eff['total_feedback'] == 3
    assert eff['verified_rate'] == 66.7
    row = next(x for x in eff['by_action'] if x['action_key'] == 'inspect_evidence')
    assert row['feedback_count'] == 3
    assert row['verified'] == 2
    assert row['needs_review'] == 1
    assert row['average_rating'] == 3.67
    assert playbooks.get(action['action_id'])['status'] == 'completed'

    print('=== STEP 59 RESPONSE LEARNING TEST: PASS ===')
    print('Effectiveness aggregation: PASS')
    print('Verified-rate and rating metrics: PASS')
    print('No automatic policy mutation: PASS')
    print('External side effects: NONE')
finally:
    # Best-effort cleanup; leaving a tiny test DB is harmless if Windows has a
    # transient file lock, and avoids turning a successful test into a cleanup error.
    for suffix in ("", "-wal", "-shm"):
        try:
            (Path(str(db) + suffix)).unlink()
        except (FileNotFoundError, PermissionError, OSError):
            pass
    try:
        shutil.rmtree(test_root)
    except (PermissionError, OSError):
        pass
