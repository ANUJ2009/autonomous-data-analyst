from pathlib import Path
import pandas as pd
from app.question.question_service import answer_complex_question

df = pd.read_csv(Path("data/sample_sales.csv"))

cases = [
    "Which product generated the highest revenue?",
    "Which product generated the highest revenue and what should we do next?",
    "Which product generated the highest revenue and what do you recommend?",
]
for q in cases:
    result = answer_complex_question(df, q, "step12test", Path("output") / "runs" / "step12test")
    assert result["grounded"] is True
    assert result.get("answer")
    print(f"PASS: {q}")
    print(" ->", result["answer"])
    if result.get("steps"):
        print(" -> steps:", len(result["steps"]))
print("=== STEP 12 QUESTION ORCHESTRATION TEST: PASS ===")
