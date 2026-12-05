import json
import os

from app.ingestion.loader import load_dataset
from app.orchestrator.orchestrator import run_autonomous_analysis
from app.insights.insight_engine import generate_insight_report
from app.llm.llm_adapter import (
    LLMConfig,
    generate_llm_report,
)


df = load_dataset("data/sample_sales.csv")

evidence = run_autonomous_analysis(
    df,
    output_dir="output/orchestration",
)

deterministic_report = generate_insight_report(evidence)

# Offline by default. This proves the LLM boundary without an API key.
config = LLMConfig(
    provider=os.getenv("LLM_PROVIDER", "mock"),
    model=os.getenv("LLM_MODEL", "gpt-5.6-luna"),
)

report = generate_llm_report(
    deterministic_report,
    config=config,
)

os.makedirs("output/llm", exist_ok=True)

path = "output/llm/llm_report.json"

with open(
    path,
    "w",
    encoding="utf-8",
) as f:
    json.dump(
        report,
        f,
        indent=2,
        ensure_ascii=False,
        default=str,
    )

print("\n=== AUTONOMOUS DATA ANALYST ===")
print("=== STEP 9: LLM INTEGRATION ===\n")

print("Provider:", report["provider"])
print("Model:", report["model"])
print("Grounded:", report["grounded"])

print("\nSUMMARY")
print(report["narrative"]["summary"])

print("\nKEY INSIGHTS")

for index, item in enumerate(
    report["narrative"]["key_insights"],
    start=1,
):
    print(
        f"{index}. "
        f"[{item['severity'].upper()}] "
        f"{item['title']}: "
        f"{item['explanation']}"
    )

print("\nRECOMMENDATIONS")

for index, item in enumerate(
    report["narrative"]["recommendations"],
    start=1,
):
    print(
        f"{index}. "
        f"[{item['priority'].upper()}] "
        f"{item['action']}"
    )

print("\nCAVEATS")
for caveat in report["narrative"]["caveats"]:
    print("-", caveat)

print(f"\nLLM report: {path}")
