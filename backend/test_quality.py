from pprint import pprint

from app.ingestion.loader import load_dataset
from app.quality.quality_checker import generate_quality_report


df = load_dataset("data/sample_sales.csv")
report = generate_quality_report(df)

print("\n=== AUTONOMOUS DATA ANALYST ===")
print("=== DATA QUALITY REPORT ===\n")

print("QUALITY SCORE")
pprint(report["quality_score"])

print("\nMISSING VALUES")
pprint(report["missing_values"])

print("\nDUPLICATE ROWS")
pprint(report["duplicate_rows"])

print("\nOUTLIERS")
pprint(report["outliers"])

print("\nCATEGORY INCONSISTENCIES")
pprint(report["category_inconsistencies"])

print("\nINVALID VALUES")
pprint(report["invalid_values"])
