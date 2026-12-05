from app.ingestion.loader import load_dataset
from app.ingestion.detector import detect_column_types
from app.profiling.profiler import profile_dataset


df = load_dataset("data/sample_sales.csv")

profile = profile_dataset(df)
column_types = detect_column_types(df)

print("\nDATASET PROFILE")
print(profile)

print("\nCOLUMN TYPES")
for column, column_type in column_types.items():
    print(f"{column}: {column_type}")
