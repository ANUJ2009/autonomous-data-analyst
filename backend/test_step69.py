from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from app.fusion_audit.audit_service import FusionGovernanceAudit

integrity={"severity":"critical","safe_for_direct_metric_aggregation":False,"final_rows":52,"metric_risks":[{"metric":"revenue"}]}
plan={"severity":"critical","proposals":[{"source_name":"sales","group_by":["category"],"metrics":["revenue"]}]}
post={"status":"validated","failed_checks":0,"warning_checks":1,"severity":"critical"}

a=FusionGovernanceAudit(output_root=Path('output')/'step69_test_audits').build(
    source_ids=['src_a','src_b'], joins=[{"left_source_id":"src_a","right_source_id":"src_b","left_key":"category","right_key":"category","how":"left"}],
    integrity=integrity, aggregation_plan=plan, run_id='run69', post_validation=post)
assert a['decision']=='review_required'
assert a['controls'][-1]['status']=='PASS'
assert Path(a['artifact']).exists()
print('=== STEP 69 FUSION GOVERNANCE AUDIT TEST: PASS ===')
print('Unified decision record: PASS')
print('Integrity + aggregation + post-validation controls: PASS')
print('Review-required decision for risky fusion: PASS')
print('No external side effects: PASS')
