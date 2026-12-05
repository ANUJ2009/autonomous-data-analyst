import json
import os

from app.ingestion.loader import load_dataset
from app.orchestrator.orchestrator import run_autonomous_analysis


df = load_dataset("data/sample_sales.csv")

evidence = run_autonomous_analysis(
    df,
    output_dir="output/orchestration",
)

print("\n=== AUTONOMOUS DATA ANALYST ===")
print("=== STEP 7: ANALYSIS ORCHESTRATOR ===\n")

print("DATASET")
print(evidence["dataset"])

print("\nPLAN / EXECUTION SUMMARY")
print(evidence["plan_summary"])

print("\nTASK EXECUTION")

for item in evidence["execution_results"]:
    status = item["status"].upper()
    print(
        f"{item['task_id']:02d}. "
        f"[{status}] "
        f"{item['tool']} -> "
        f"{item['question']}"
    )

    if item["status"] == "failed":
        print(f"    ERROR: {item['error']}")

chart_files = []

for item in evidence["execution_results"]:
    if item["status"] != "completed":
        continue

    chart_path = (
        item.get("evidence", {})
        .get("chart_path")
    )

    if chart_path:
        chart_files.append(chart_path)

print("\nGENERATED CHARTS")
for path in chart_files:
    print(f"- {path}")

os.makedirs("output/orchestration", exist_ok=True)

json_path = "output/orchestration/evidence_package.json"

with open(
    json_path,
    "w",
    encoding="utf-8",
) as f:
    json.dump(
        evidence,
        f,
        indent=2,
        default=str,
    )

print(f"\nEvidence package: {json_path}")
print(
    f"Completed: {evidence['plan_summary']['completed_tasks']} | "
    f"Failed: {evidence['plan_summary']['failed_tasks']}"
)
