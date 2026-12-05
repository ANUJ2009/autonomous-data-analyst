from pathlib import Path
import pandas as pd
from app.cleaning.cleaning_engine import build_cleaning_report, apply_safe_cleaning
from app.services.analysis_service import run_full_analysis

DATA = Path("data") / "sample_sales.csv"

def main():
    df = pd.read_csv(DATA)
    report = build_cleaning_report(df)
    assert "suggestions" in report
    cleaned, meta = apply_safe_cleaning(df)
    assert len(cleaned) == len(df)
    result = run_full_analysis(df, run_id="step15_test")
    assert "cleaning" in result
    assert "summary" in result["cleaning"]
    print("=== STEP 15 DATA CLEANING TEST: PASS ===")
    print("Suggestions:", result["cleaning"]["summary"]["total_suggestions"])
    print("Safe fixes:", result["cleaning"]["summary"]["safe_fixes"])
    print("Review items:", result["cleaning"]["summary"]["review_items"])
    print("Safe preview changes:", len(meta["changes"]))

if __name__ == "__main__":
    main()
