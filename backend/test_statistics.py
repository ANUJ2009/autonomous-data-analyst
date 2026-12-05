from pprint import pprint

from app.ingestion.loader import load_dataset
from app.statistics.statistical_engine import (
    analyze_correlation,
    generate_statistical_overview,
    linear_regression,
)


df = load_dataset("data/sample_sales.csv")

print("\n=== AUTONOMOUS DATA ANALYST ===")
print("=== STATISTICAL ANALYSIS ENGINE ===\n")

print("CORRELATION: revenue vs discount")
pprint(analyze_correlation(df, "revenue", "discount"))

print("\nREGRESSION: discount -> revenue")
pprint(linear_regression(df, "discount", "revenue"))

print("\nSTATISTICAL OVERVIEW")
overview = generate_statistical_overview(df)

print("Sample size:", overview["sample_size"])
print("Numeric analysis columns:", overview["numeric_columns"])
print("Identifiers excluded:", overview["identifier_columns_excluded"])

print("\nMean confidence intervals:")
pprint(overview["mean_confidence_intervals"])

print("\nCorrelation tests:")
for result in overview["correlations"]:
    print(
        f"- {result['variable_x']} vs {result['variable_y']}: "
        f"r={result['coefficient']}, "
        f"p={result['p_value']} | "
        f"{result['statistical_interpretation']}"
    )

print("\nRegression results:")
for result in overview["regressions"]:
    print(
        f"- {result['predictor']} -> {result['target']}: "
        f"slope={result['slope']}, "
        f"R²={result['r_squared']}"
    )
