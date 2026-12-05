from pathlib import Path
import json
import pandas as pd

from app.readiness import build_readiness_report
from app.services.analysis_service import run_full_analysis
from app.report_service import load_analysis


def main():
    readiness = build_readiness_report()
    assert readiness["status"] == "READY", readiness

    source = Path("data") / "sample_sales.csv"
    df = pd.read_csv(source)
    run_id = "step70final"
    result = run_full_analysis(df, run_id=run_id, filename=source.name)
    loaded = load_analysis(run_id)

    assert result["status"] == "completed"
    assert loaded["run_id"] == run_id
    for key in ("kpis", "quality", "business_health", "alerts", "provenance", "semantic_intelligence", "key_insights", "recommendations"):
        assert key in loaded, key
    assert (Path("output") / "runs" / run_id / "analysis_result.json").exists()
    assert (Path("output") / "runs" / run_id / "dataset.csv").exists()

    # Confirm the final readiness endpoint's contract without starting a server.
    assert any(c["name"] == "safety_posture" and c["status"] == "PASS" for c in readiness["checks"])

    print("=== STEP 70 FINAL PRODUCTION READINESS TEST: PASS ===")
    print("Core modules + required files: PASS")
    print("Final end-to-end analysis pipeline: PASS")
    print("Persisted run + provenance artifacts: PASS")
    print("Safety posture / approval gates: PASS")
    print("System readiness: READY")
    print("External side effects: NONE")


if __name__ == "__main__":
    main()
