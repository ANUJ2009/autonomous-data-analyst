
import pandas as pd
from pathlib import Path
from tempfile import TemporaryDirectory

from app.gemini.temporal_engine import (
    execute_temporal_plan,
)

df = pd.DataFrame({
    "order_date": [
        "2025-01-01",
        "2025-03-31",
        "2025-04-01",
        "2025-06-30",
        "2025-07-01",
        "2025-09-30",
        "2025-10-01",
        "2025-12-31",
    ],
    "product": [
        "Laptop", "Phone",
        "Laptop", "Phone",
        "Laptop", "Phone",
        "Laptop", "Phone",
    ],
    "revenue": [
        1000, 800,
        1200, 900,
        600, 850,
        1500, 1000,
    ],
})

base_plan = {
    "metric": "revenue",
    "date_column": "order_date",
    "frequency": "quarterly",
    "aggregation": "sum",
}

with TemporaryDirectory() as directory:

    output = Path(directory)

    # TEST 1: Quarterly aggregation

    result = execute_temporal_plan(
        df,
        {
            **base_plan,
            "operation": "temporal_aggregate",
        },
        "test82d",
        output,
    )

    values = [
        row["value"]
        for row in result["evidence"]["periods"]
    ]

    assert values == [
        1800, 2100, 1450, 2500
    ]

    print("TEST 1: Quarterly aggregation PASS")
    print(result["answer"])

    # TEST 2: Segment decline

    result = execute_temporal_plan(
        df,
        {
            **base_plan,
            "operation": "quarterly_segment_decline",
            "dimension": "product",
        },
        "test82d",
        output,
    )

    assert (
        result["evidence"]["selected_segment"]
        == "Laptop"
    )

    assert (
        result["evidence"]["selected_period"]
        == "Q3 2025"
    )

    assert abs(
        result["evidence"]["selected_change_percent"]
        + 50
    ) < 0.001

    print("\nTEST 2: Segment decline PASS")
    print(result["answer"])

    # TEST 3: Quarterly average

    result = execute_temporal_plan(
        df,
        {
            **base_plan,
            "operation": "temporal_aggregate",
            "aggregation": "mean",
        },
        "test82d",
        output,
    )

    values = [
        row["value"]
        for row in result["evidence"]["periods"]
    ]

    assert values == [
        900, 1050, 725, 1250
    ]

    print("\nTEST 3: Quarterly average PASS")

    # TEST 4: Missing metric protection

    try:
        execute_temporal_plan(
            df,
            {
                **base_plan,
                "metric": "profit",
            },
            "test82d",
            output,
        )
    except ValueError:
        print("\nTEST 4: Missing metric protection PASS")
    else:
        raise AssertionError(
            "Missing metric was not rejected."
        )

    # TEST 5: Partial quarter detection

    partial_df = df.iloc[:-1].copy()

    result = execute_temporal_plan(
        partial_df,
        {
            **base_plan,
            "operation": "temporal_aggregate",
        },
        "test82d",
        output,
    )

    assert "Q4 2025" in result[
        "evidence"
    ]["coverage"]["potentially_partial_periods"]

    print("\nTEST 5: Partial quarter detection PASS")

print("\nSTEP 82D TEMPORAL ENGINE TEST: PASS")
