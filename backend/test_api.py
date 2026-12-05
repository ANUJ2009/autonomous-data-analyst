from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

BASE = Path(__file__).resolve().parent
sample = BASE / "data" / "sample_sales.csv"

client = TestClient(app)

health = client.get("/api/health")
assert health.status_code == 200, health.text
assert health.json()["status"] == "ok"

with sample.open("rb") as handle:
    response = client.post(
        "/api/analyze",
        files={"file": (sample.name, handle, "text/csv")},
    )

assert response.status_code == 200, response.text
payload = response.json()
assert payload["status"] == "completed"
assert payload["kpis"]["revenue"] == 700000.0
assert payload["kpis"]["profit"] == 175000.0
assert payload["kpis"]["orders"] == 10
assert payload["kpis"]["margin_percent"] == 25.0
assert len(payload["key_insights"]) > 0
assert len(payload["charts"]) > 0

print("=== STEP 10 API TEST: PASS ===")
print("Health: PASS")
print("Upload + autonomous pipeline: PASS")
print(f"Run ID: {payload['run_id']}")
print(f"KPIs: revenue={payload['kpis']['revenue']}, profit={payload['kpis']['profit']}, orders={payload['kpis']['orders']}, margin={payload['kpis']['margin_percent']}%")
print(f"Insights: {len(payload['key_insights'])}")
print(f"Recommendations: {len(payload['recommendations'])}")
print(f"Charts: {len(payload['charts'])}")
