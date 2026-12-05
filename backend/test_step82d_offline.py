import pandas as pd

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.gemini.hybrid_analyst import (
    answer_hybrid_question,
)

df = pd.DataFrame({
    "order_date": [
        "2025-01-01",
        "2025-03-31",
        "2025-04-01",
        "2025-06-30",
    ],
    "product": [
        "Laptop",
        "Phone",
        "Laptop",
        "Phone",
    ],
    "revenue": [
        1000, 800, 1200, 900
    ],
})

with TemporaryDirectory() as directory:

    output = Path(directory)

    # Simulate Gemini being unavailable

    with patch(
        "app.gemini.hybrid_analyst.create_gemini_plan",
        return_value=None,
    ):

        temporal_questions = [
            "Show total revenue grouped by calendar quarter.",
            "Show monthly revenue trend.",
            "Which quarter had the highest revenue?",
            "Show yearly revenue.",
        ]

        # TEST 1: Temporal fallback protection

        for question in temporal_questions:

            try:
                answer_hybrid_question(
                    df,
                    question,
                    "test82d_offline",
                    output,
                )

            except ValueError as exc:

                assert (
                    "could not be safely" in str(exc)
                ), str(exc)

                print(f"PASS: {question}")
                print(f"Safe response: {exc}\n")

            else:
                raise AssertionError(
                    f"Unsafe fallback: {question}"
                )

        print("TEST 1: TEMPORAL PROTECTION PASS")

        # TEST 2: Normal fallback

        result = answer_hybrid_question(
            df,
            "What is the total revenue?",
            "test82d_offline",
            output,
        )

        print("\nAnswer:", result["answer"])
        print("Intent:", result["intent"])
        print("AI assistance:", result["ai_assistance"])

        assert result["intent"] == "aggregate"

        assert "3,900" in result["answer"]

        assert (
            result["ai_assistance"]["planner"]
            == "existing_rule_engine"
        )

        print("TEST 2: NORMAL FALLBACK PASS")

print("\nSTEP 82D OFFLINE PROTECTION TEST: PASS")