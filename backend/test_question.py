from pathlib import Path
from fastapi.testclient import TestClient
from app.main import app

BASE = Path(__file__).resolve().parent
sample = BASE / "data" / "sample_sales.csv"
client = TestClient(app)

with sample.open("rb") as handle:
    response = client.post("/api/analyze", files={"file": (sample.name, handle, "text/csv")})
assert response.status_code == 200, response.text
run_id = response.json()["run_id"]

questions = [
    "Which product generated the highest revenue?",
    "What is the total revenue?",
    "Show the monthly revenue trend.",
    "What is the relationship between cost and revenue?",
]
for question in questions:
    r = client.post("/api/ask", json={"run_id": run_id, "question": question})
    assert r.status_code == 200, (question, r.text)
    payload = r.json()
    assert payload["grounded"] is True
    assert payload["answer"]

print("=== STEP 11 QUESTION TEST: PASS ===")
print(f"Run ID: {run_id}")
for q in questions:
    r = client.post("/api/ask", json={"run_id": run_id, "question": q})
    print(f"PASS: {q} -> {r.json()['intent']}")
