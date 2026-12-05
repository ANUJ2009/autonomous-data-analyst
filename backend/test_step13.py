from pathlib import Path
from fastapi.testclient import TestClient
from app.main import app

BASE = Path(__file__).resolve().parent
sample = BASE / "data" / "sample_sales.csv"
client = TestClient(app)

with sample.open("rb") as handle:
    r = client.post("/api/analyze", files={"file": (sample.name, handle, "text/csv")})
assert r.status_code == 200, r.text
run_id = r.json()["run_id"]

questions = [
    "Which product generated the highest revenue?",
    "Why?",
    "What about the second best?",
    "Compare it with the second best.",
]
results=[]
for q in questions:
    r = client.post("/api/ask", json={"run_id": run_id, "question": q})
    assert r.status_code == 200, (q, r.text)
    data=r.json()
    assert data["grounded"] is True
    assert data["answer"]
    results.append((q, data["intent"], data["answer"]))

h=client.get(f"/api/history/{run_id}")
assert h.status_code == 200, h.text
assert h.json()["count"] == len(questions), h.text

print("=== STEP 13 CONVERSATION MEMORY TEST: PASS ===")
for q,intent,answer in results:
    print(f"PASS: {q} -> {intent}")
print(f"History turns: {h.json()['count']}")
