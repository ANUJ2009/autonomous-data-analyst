from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pandas as pd
from app.anomaly import detect_anomalies

# 8 monthly observations with a clear revenue spike.
dates = pd.date_range("2026-01-01", periods=8, freq="MS")
rows = []
values = [100, 102, 98, 101, 99, 103, 100, 250]
for d, v in zip(dates, values):
    rows.append({"order_date": d.strftime("%Y-%m-%d"), "product": "A", "region": "North", "revenue": v, "cost": v * .7})
report = detect_anomalies(pd.DataFrame(rows))
assert report["alert_count"] > 0, report
assert any(a["type"] == "time_change" for a in report["alerts"]), report
print("Primary metric:", report["primary_metric"])
print("Status:", report["status"])
print("Alerts:", report["alert_count"])
for a in report["alerts"]:
    print("-", a["severity"], a["message"])
print("=== STEP 19 ANOMALY DETECTION TEST: PASS ===")
