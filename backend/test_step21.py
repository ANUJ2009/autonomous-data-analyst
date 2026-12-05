from pathlib import Path
import pandas as pd
from app.services.analysis_service import run_full_analysis

CSV = Path(__file__).parent / "data" / "sample_sales.csv"

def main():
    result = run_full_analysis(pd.read_csv(CSV), run_id="step21test")
    alerts = result["alerts"]
    assert "status" in alerts
    assert alerts["alert_count"] == alerts["critical_count"] + alerts["warning_count"] + alerts["info_count"]
    assert isinstance(alerts["alerts"], list)
    print("Alert status:", alerts["status"])
    print("Alert count:", alerts["alert_count"])
    print("Automated alert engine: PASS")
    print("=== STEP 21 AUTOMATED ALERT TEST: PASS ===")

if __name__ == "__main__":
    main()
