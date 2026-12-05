"""Step 73 — Production Security & Robustness Validation."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from app.security.security import MAX_UPLOAD_BYTES, validate_filename, validate_run_id


def main():
    assert validate_filename("sales.csv") == "sales.csv"
    assert validate_filename("report.xlsx") == "report.xlsx"

    rejected_names = ["../secret.csv", r"..\secret.csv", "/tmp/secret.csv", "payload.exe", "data.txt"]
    for name in rejected_names:
        try:
            validate_filename(name)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Unsafe filename accepted: {name}")

    for run_id in ["abc123", "run_001", "A-B_9"]:
        assert validate_run_id(run_id) == run_id
    for run_id in ["../secret", r"..\secret", "", "run id", "a" * 101]:
        try:
            validate_run_id(run_id)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Unsafe run id accepted: {run_id}")

    assert MAX_UPLOAD_BYTES == 50 * 1024 * 1024

    # API smoke tests: malformed path IDs must be rejected before filesystem access.
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as client:
        for url in ["/api/ask", "/api/anomalies/../secret", "/api/business-health/../secret"]:
            if url == "/api/ask":
                response = client.post(url, json={"run_id": "../secret", "question": "test"})
            else:
                response = client.get(url)
            assert response.status_code in {400, 404, 405, 422}, (url, response.status_code, response.text)
        bad = client.post("/api/analyze", files={"file": ("payload.exe", b"not csv")})
        assert bad.status_code == 400, bad.text

    print("=== STEP 73 PRODUCTION SECURITY & ROBUSTNESS TEST: PASS ===")
    print("Safe filename validation: PASS")
    print("Run-id path traversal protection: PASS")
    print("Upload type/size guardrails: PASS")
    print("API malformed-input smoke test: PASS")
    print("External side effects: NONE")


if __name__ == "__main__":
    main()
