from pathlib import Path
import sys, tempfile
sys.path.insert(0, str(Path(__file__).resolve().parent))
from app.notifications import NotificationService

with tempfile.TemporaryDirectory() as td:
    ns=NotificationService(Path(td)/"registry.db")
    a=ns.create(severity="critical", title="Refresh failed", message="Monitoring refresh failed", notification_type="monitoring_error")
    b=ns.create(severity="info", title="Dataset changed", message="profit changed by -52%", notification_type="monitoring", evidence={"changed_metrics":[{"percent_change":-52}]})
    ordered=ns.prioritized()
    assert ordered[0]["notification_id"]==a["notification_id"]
    assert a["priority_level"] in {"urgent","high"}
    assert b["priority_score"]>25
print("=== STEP 51 ALERT PRIORITIZATION TEST: PASS ===")
