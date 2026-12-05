from pathlib import Path
import os
import shutil
import tempfile

from app.actions.response_service import ResponsePlaybookService
from app.actions.execution_service import ResponseExecutionService
from app.actions.feedback_service import ResponseFeedbackService
from app.actions.policy_service import ResponsePolicyLearningService

root = Path(tempfile.gettempdir()) / f"autonomous_data_analyst_step60_{os.getpid()}"
root.mkdir(parents=True, exist_ok=True)
db = root / "registry.db"
for suffix in ("", "-wal", "-shm"):
    try: (Path(str(db)+suffix)).unlink()
    except FileNotFoundError: pass

try:
    playbooks = ResponsePlaybookService(db)
    execute = ResponseExecutionService(db)
    feedback = ResponseFeedbackService(db)
    policy = ResponsePolicyLearningService(db)

    incident = {
        'incident_id':'inc_step60', 'title':'Revenue changed', 'severity':'warning',
        'priority_score':55, 'owner_queue':'operations',
        'evidence':{'incident_context':{'changed_metrics':['revenue']}},
    }
    plan = playbooks.create_plan(incident)
    action = next(a for a in plan['actions'] if a['action_key']=='inspect_evidence')
    playbooks.transition(action['action_id'],'approved','test approval')
    result = execute.execute(action['action_id'],'test_operator')
    assert result['status']=='succeeded'

    feedback.submit(action['action_id'],'verified','test_operator',5,'Confirmed.')
    feedback.submit(action['action_id'],'verified','test_operator',4,'Confirmed again.')
    feedback.submit(action['action_id'],'needs_review','test_operator',2,'Needs investigation.')

    generated = policy.generate()
    assert generated['generated'] == 1
    rec = generated['recommendations'][0]
    assert rec['action_key']=='inspect_evidence'
    assert rec['recommendation_type']=='review'
    assert rec['status']=='proposed'

    decided = policy.decide(rec['recommendation_id'],'approve','test_operator','Approved for governance review.')
    assert decided['status']=='approved'
    assert playbooks.get(action['action_id'])['status']=='completed'
    assert policy.summary()['approved']==1
    assert 'never auto-mutated' in policy.guardrail()

    print('=== STEP 60 GOVERNED RESPONSE POLICY LEARNING TEST: PASS ===')
    print('Evidence threshold + recommendation generation: PASS')
    print('Operator approval audit: PASS')
    print('No automatic executable-policy mutation: PASS')
    print('External side effects: NONE')
finally:
    for suffix in ("", "-wal", "-shm"):
        try: (Path(str(db)+suffix)).unlink()
        except (FileNotFoundError, PermissionError, OSError): pass
    try: shutil.rmtree(root)
    except (PermissionError, OSError): pass
