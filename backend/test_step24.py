from pathlib import Path
import pandas as pd
from app.versioning import DatasetVersionRegistry, compare_dataframes

DB = Path("output") / "step24_test_registry.db"
if DB.exists(): DB.unlink()

r = DatasetVersionRegistry(DB)
a = pd.DataFrame({"product":["A","B"], "revenue":[100,200], "region":["N","S"]})
b = pd.DataFrame({"product":["A","B","C"], "revenue":[120,200,300], "region":["N","S","N"]})
first = r.register(a, "run1", "sales.csv", "ds_test")
second = r.register(b, "run2", "sales.csv", "ds_test")
assert second["version_number"] == 2
c = compare_dataframes(b, a)
assert c["available"] is True
assert c["rows"]["delta"] == 1
assert any(x["column"] == "revenue" for x in c["changed_columns"])
assert any(x["type"] == "unique_values_changed" for x in c["changed_columns"])
print("=== STEP 24 DATASET VERSIONING TEST: PASS ===")
print("Version 1:", first["version_number"])
print("Version 2:", second["version_number"])
print("Row delta:", c["rows"]["delta"])
print("Detected changes:", c["change_count"])
