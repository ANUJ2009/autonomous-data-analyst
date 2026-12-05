from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

print("=== STEP 14 REPORT EXPORT TEST ===")
health = client.get("/api/health")
assert health.status_code == 200
sample = Path("data/sample_sales.csv")
with sample.open("rb") as handle:
    response = client.post("/api/analyze", files={"file": (sample.name, handle, "text/csv")})
assert response.status_code == 200, response.text
run_id = response.json()["run_id"]
for fmt in ("json", "html", "pdf"):
    r = client.get(f"/api/report/{run_id}?format={fmt}")
    assert r.status_code == 200, (fmt, r.text[:500])
    print(f"PASS: {fmt} report")
print("=== STEP 14 REPORT EXPORT TEST: PASS ===")
