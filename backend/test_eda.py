from pprint import pprint

from app.ingestion.loader import load_dataset
from app.eda.eda_engine import (
    detect_date_columns,
    generate_eda_summary,
)


df = load_dataset("data/sample_sales.csv")

print("\n=== COLUMN DTYPES ===")
print(df.dtypes)

print("\n=== DATE DETECTION TEST ===")
print(detect_date_columns(df))

eda = generate_eda_summary(df)

print("\n=== AUTONOMOUS DATA ANALYST ===")
print("=== AUTOMATED EDA REPORT ===\n")

print("DATASET")
pprint(eda["dataset"])

print("\nDESCRIPTIVE STATISTICS")
pprint(eda["descriptive_statistics"])

print("\nCATEGORICAL SUMMARY")
pprint(eda["categorical_summary"])

print("\nSTRONGEST CORRELATIONS")
pprint(eda["strongest_correlations"])

print("\nGROUP ANALYSIS")
pprint(eda["group_analysis"])

print("\nTREND ANALYSIS")
pprint(eda["trend_analysis"])

print("\nAUTOMATIC FINDINGS")
for finding in eda["findings"]:
    print(f"- {finding['message']}")
