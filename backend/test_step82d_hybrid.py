import pandas as pd
from pathlib import Path
from tempfile import TemporaryDirectory
from dotenv import load_dotenv

load_dotenv(override=True)

from app.gemini.hybrid_analyst import (
    create_gemini_plan,
    answer_hybrid_question,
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

question = (
    "Show total revenue grouped by "
    "calendar quarter, not by month."
)

print("\nTEST 1: GEMINI PLANNER")

plan = create_gemini_plan(question, df)

print("Generated plan:", plan)

assert plan is not None
assert plan["operation"] == "temporal_aggregate"
assert plan["time_grain"] == "quarter"
assert plan["metric"] == "revenue"
assert plan["date_column"] == "order_date"
assert plan["aggregation"] == "sum"

print("GEMINI PLANNER: PASS")

with TemporaryDirectory() as directory:

    print("\nTEST 2: HYBRID EXECUTION")

    result = answer_hybrid_question(
        df,
        question,
        "test82d_hybrid",
        Path(directory),
    )

    print("Answer:", result["answer"])
    print("Intent:", result.get("intent"))
    print("AI assistance:", result.get("ai_assistance"))

    values = [
        row["value"]
        for row in result["evidence"]["periods"]
    ]

    assert values == [
        1800, 2100, 1450, 2500
    ]

    print("HYBRID EXECUTION: PASS")

print("\nSTEP 82D HYBRID INTEGRATION: PASS")