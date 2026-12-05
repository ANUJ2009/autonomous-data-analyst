from app.ingestion.loader import load_dataset
from app.planner.analysis_planner import (
    build_analysis_plan,
    summarize_plan,
)


df = load_dataset("data/sample_sales.csv")
plan = build_analysis_plan(df)
summary = summarize_plan(plan)

print("\n=== AUTONOMOUS DATA ANALYST ===")
print("=== STEP 6: AI ANALYSIS PLANNER ===\n")

print("DATASET")
print(plan["dataset"])

print("\nSEMANTIC ROLES")
print(plan["semantic_roles"])

print("\nPLAN SUMMARY")
print(summary)

print("\nANALYSIS TASKS")

for index, task in enumerate(plan["tasks"], start=1):
    print(
        f"{index}. "
        f"[{task['priority'].upper()}] "
        f"{task['tool']} -> {task['task']} | "
        f"{task['question']}"
    )
