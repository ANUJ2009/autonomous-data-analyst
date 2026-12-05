from pathlib import Path
import pandas as pd

from app.gemini.hybrid_analyst import validate_plan, _quarter_decline


def test_plan_rejects_unknown_dataset_columns():
    df = pd.DataFrame({"Revenue": [10], "Segment": ["Retail"], "Order Date": ["2026-01-01"]})
    plan = {"operation": "quarter_decline_by_segment", "metric": "Revenue", "dimension": "Segment",
            "date_column": "Made Up Date", "aggregation": "sum", "time_grain": "quarter",
            "direction": "decrease", "clarification": ""}
    assert validate_plan(plan, df) is None


def test_quarterly_decline_is_calculated_from_data(tmp_path: Path):
    df = pd.DataFrame({
        "Revenue": [100, 90, 80, 60, 100, 110, 105, 100],
        "Segment": ["Retail"] * 4 + ["Online"] * 4,
        "Order Date": ["2025-01-10", "2025-04-10", "2025-07-10", "2025-10-10",
                       "2025-01-12", "2025-04-12", "2025-07-12", "2025-10-12"],
    })
    plan = {"operation": "quarter_decline_by_segment", "metric": "Revenue", "dimension": "Segment",
            "date_column": "Order Date", "aggregation": "sum", "time_grain": "quarter",
            "direction": "decrease", "clarification": ""}
    result = _quarter_decline(df, plan, "test82", tmp_path)
    assert result["evidence"]["largest_decline"]["segment"] == "Retail"
    assert result["evidence"]["largest_decline"]["quarter"] == "Q4 2025"
    assert result["evidence"]["largest_decline"]["change_percent"] == -25.0
    assert result["chart"]["url"].startswith("/outputs/runs/test82/questions/")
    assert list((tmp_path / "questions").glob("question_*.html"))
