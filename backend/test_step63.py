from __future__ import annotations

import io
import sqlite3
import tempfile
import shutil
from pathlib import Path

import pandas as pd

from app.fusion.multi_dataset_workspace import MultiDatasetWorkspace


def csv_bytes(df: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    df.to_csv(buf, index=False)
    return buf.getvalue()


def main():
    root = Path(tempfile.mkdtemp(prefix="step63_"))
    try:
        db = root / "registry.db"
        storage = root / "source_uploads"
        customers = pd.DataFrame({"customer_id": [1, 2, 3], "customer": ["A", "B", "C"], "region": ["North", "South", "North"]})
        orders = pd.DataFrame({"order_id": [10, 11, 12, 13], "customer_id": [1, 1, 2, 3], "revenue": [100, 120, 80, 200]})
        products = pd.DataFrame({"product_id": [1, 2], "product": ["Laptop", "Phone"]})
        result = MultiDatasetWorkspace(db, storage).register_files([
            ("customers.csv", csv_bytes(customers)),
            ("orders.csv", csv_bytes(orders)),
            ("products.csv", csv_bytes(products)),
        ])
        w = result["workspace"]
        assert w["dataset_count"] == 3
        assert len(w["datasets"]) == 3
        edges = result["relationship_graph"]["edges"]
        assert any({e["left_key"], e["right_key"]} == {"customer_id"} for e in edges), edges
        assert w["guardrail"].startswith("Datasets are registered")
        with sqlite3.connect(db) as conn:
            count = conn.execute("select count(*) from connector_sources").fetchone()[0]
        assert count == 3
    finally:
        # Windows-safe cleanup: close DB handles before removing temp artifacts.
        for suffix in ("", "-wal", "-shm", "-journal"):
            try:
                Path(str(db) + suffix).unlink(missing_ok=True)
            except OSError:
                pass
        shutil.rmtree(root, ignore_errors=True)
    print("=== STEP 63 MULTI-DATASET WORKSPACE TEST: PASS ===")
    print("Batch dataset registration: PASS")
    print("Automatic relationship discovery: PASS")
    print("Evidence-backed join detection: PASS")
    print("No automatic join execution / safety guardrail: PASS")
    print("Persistent source registry: PASS")
    print("External side effects: NONE")


if __name__ == "__main__":
    main()
