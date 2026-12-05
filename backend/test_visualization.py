import os

from app.ingestion.loader import load_dataset
from app.visualization.visualization_engine import (
    build_visualization_plan,
    create_chart,
)


df = load_dataset("data/sample_sales.csv")

plan = build_visualization_plan(df)

print("\n=== AUTONOMOUS DATA ANALYST ===")
print("=== VISUALIZATION ENGINE ===\n")

print("DATASET")
print(plan["dataset"])

print("\nRECOMMENDED CHARTS")

for index, item in enumerate(plan["recommended_charts"], start=1):
    print(
        f"{index}. "
        f"{item['purpose']} -> "
        f"{item['selection']['chart_type']} | "
        f"{item['selection']['reason']}"
    )

os.makedirs("output/charts", exist_ok=True)

created = 0

for index, item in enumerate(plan["recommended_charts"], start=1):
    figure = create_chart(df, item["selection"])

    if figure is None:
        continue

    path = f"output/charts/chart_{index}.html"
    figure.write_html(path)
    created += 1
    print(f"Created: {path}")

print(f"\nTotal charts created: {created}")
