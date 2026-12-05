import json
import os

from app.ingestion.loader import load_dataset
from app.orchestrator.orchestrator import run_autonomous_analysis
from app.insights.insight_engine import generate_insight_report


df = load_dataset("data/sample_sales.csv")

evidence = run_autonomous_analysis(
    df,
    output_dir="output/orchestration",
)

report = generate_insight_report(evidence)

os.makedirs("output/insights", exist_ok=True)

report_path = "output/insights/insight_report.json"

with open(
    report_path,
    "w",
    encoding="utf-8",
) as f:
    json.dump(
        report,
        f,
        indent=2,
        default=str,
    )

print("\n=== AUTONOMOUS DATA ANALYST ===")
print("=== STEP 8: INSIGHT GENERATION ENGINE ===\n")

print("REPORT SUMMARY")
print(report["summary"])

print("\nKEY INSIGHTS")

for index, insight in enumerate(
    report["key_insights"],
    start=1,
):
    print(
        f"{index}. "
        f"[{insight['severity'].upper()}] "
        f"{insight['title']}: "
        f"{insight['message']}"
    )

print("\nRECOMMENDATIONS")

for index, recommendation in enumerate(
    report["recommendations"],
    start=1,
):
    print(
        f"{index}. "
        f"[{recommendation['priority'].upper()}] "
        f"{recommendation['action']}"
    )

print("\nLLM INTEGRATION BOUNDARY")
print(
    report["llm_context"]["instruction"]
)

print(f"\nInsight report: {report_path}")
