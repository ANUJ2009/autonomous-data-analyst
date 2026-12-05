from pathlib import Path
import tempfile

import pandas as pd
import pytest

from app.question.question_service import answer_question
from app.registry.registry import AnalysisRegistry
from fastapi.testclient import TestClient
from app.main import app


def sales_frame():
    return pd.DataFrame({
        "product": ["Laptop", "Phone", "Laptop", "Tablet", "Phone"],
        "total_profit": [120.0, 80.0, 60.0, 40.0, 20.0],
        "revenue": [300.0, 180.0, 150.0, 90.0, 70.0],
    })


def test_step79_grouped_profit_by_product(tmp_path):
    result = answer_question(
        sales_frame(), "What is the total profit for each product?", "step79group", tmp_path
    )
    assert result["intent"] == "grouped_aggregate"
    assert result["evidence"]["metric"] == "total_profit"
    values = {x["group"]: x["value"] for x in result["evidence"]["groups"]}
    assert values == {"Laptop": 180.0, "Phone": 100.0, "Tablet": 40.0}


def test_step79_highest_profit_product(tmp_path):
    result = answer_question(
        sales_frame(), "Which product generated the highest total profit?", "step79rank", tmp_path
    )
    assert result["intent"] == "ranking"
    assert result["evidence"]["metric"] == "total_profit"
    assert result["evidence"]["leader"] == "Laptop"
    assert result["evidence"]["value"] == 180.0


def test_step79_profit_question_never_substitutes_revenue(tmp_path):
    df = pd.DataFrame({"product": ["A", "B"], "revenue": [100, 200], "cost": [40, 90]})
    with pytest.raises(ValueError, match="no identifiable profit column"):
        answer_question(df, "What is the total profit?", "step79metric", tmp_path)


def test_step79_wide_data_does_not_invent_product_profit(tmp_path):
    df = pd.DataFrame({
        "month_number": [1, 2], "facecream": [10, 20], "facewash": [5, 7],
        "toothpaste": [8, 9], "total_units": [23, 36], "total_profit": [100, 150],
    })
    with pytest.raises(ValueError, match="no matching categorical dimension|no product/category dimension"):
        answer_question(df, "Which product generated the highest total profit?", "step79wide", tmp_path)


def test_step79_latest_run_breaks_same_second_ties_by_insert_order(tmp_path):
    registry = AnalysisRegistry(tmp_path / "registry.db")
    df = sales_frame()
    dataset = registry.register_dataset(df, "company-sales.csv")
    base = {
        "status": "completed",
        "kpis": {},
        "business_health": {},
        "alerts": {},
    }
    first = dict(base, run_id="older_run")
    second = dict(base, run_id="newer_run")
    registry.register_run(first, dataset["dataset_id"])
    registry.register_run(second, dataset["dataset_id"])
    assert registry.list_runs(1)[0]["run_id"] == "newer_run"


def test_step79_api_uses_exact_requested_run_context(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    run_dir = tmp_path / "output" / "runs" / "connectedrun"
    run_dir.mkdir(parents=True)
    sales_frame().to_csv(run_dir / "dataset.csv", index=False)
    (run_dir / "analysis_result.json").write_text(
        '{"dataset":{"filename":"company-sales.csv"}}', encoding="utf-8"
    )
    with TestClient(app) as client:
        response = client.post(
            "/api/ask",
            json={"run_id": "connectedrun", "question": "What is the total profit?"},
        )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["evidence"]["metric"] == "total_profit"
    assert payload["dataset_context"]["run_id"] == "connectedrun"
    assert payload["dataset_context"]["filename"] == "company-sales.csv"
    assert payload["dataset_context"]["rows"] == 5


def main():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        test_step79_grouped_profit_by_product(root)
        test_step79_highest_profit_product(root)
        test_step79_profit_question_never_substitutes_revenue(root)
        test_step79_wide_data_does_not_invent_product_profit(root)
        test_step79_latest_run_breaks_same_second_ties_by_insert_order(root)
    print("=== STEP 79 ASK ANALYST + PREMIUM UI REGRESSION: PASS ===")
    print("Grouped profit by product: PASS")
    print("Highest-profit product ranking: PASS")
    print("Profit/revenue metric mismatch protection: PASS")
    print("Wide-format schema limitation reported safely: PASS")
    print("Latest-run timestamp tie handling: PASS")
    print("Exact API run-context test: included in pytest suite")
    print("Premium motion layer: added; browser verification pending")


if __name__ == "__main__":
    main()
