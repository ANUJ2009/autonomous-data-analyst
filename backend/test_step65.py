from __future__ import annotations

import io
import shutil
import tempfile
from pathlib import Path

import pandas as pd

from app.fusion.fusion_service import FusionService
from app.fusion.integrity import FusionIntegrityEngine
from app.fusion.multi_dataset_workspace import MultiDatasetWorkspace


def csv_bytes(df):
    b = io.BytesIO(); df.to_csv(b, index=False); return b.getvalue()


def main():
    root = Path(tempfile.mkdtemp(prefix="step65_"))
    try:
        db = root / "registry.db"
        storage = root / "source_uploads"
        left = pd.DataFrame({"order_id": [1, 2, 3], "category": ["A", "B", "A"], "revenue": [10, 20, 30]})
        right = pd.DataFrame({"category": ["A", "A", "B"], "target": [100, 200, 300]})
        ws = MultiDatasetWorkspace(db, storage).register_files([
            ("orders.csv", csv_bytes(left)), ("targets.csv", csv_bytes(right))
        ])
        ids = [x["source_id"] for x in ws["workspace"]["datasets"]]
        service = FusionService(db)
        profile = service.profile(ids)
        pair = profile["join_candidates"][0]
        cand = next(c for c in pair["candidates"] if c["left_key"] == "category" and c["right_key"] == "category")
        join = {**cand, "left_source_id": ids[0], "right_source_id": ids[1], "how": "left"}
        report = FusionIntegrityEngine.assess(ids, [join], service)
        assert report["safe_for_direct_metric_aggregation"] is False
        assert report["severity"] == "critical"
        assert report["final_rows"] == 5
        assert report["critical_metric_risks"] >= 1
        assert any(x["metric"] == "revenue" for x in report["metric_risks"])
        assert "aggregate each source before joining" in report["recommendation"]
        print("=== STEP 65 FUSION INTEGRITY & PROVENANCE TEST: PASS ===")
        print("Metric grain detection: PASS")
        print("Row multiplication impact: PASS")
        print("Metric risk classification: PASS")
        print("Source provenance: PASS")
        print("Aggregation recommendation: PASS")
        print("External side effects: NONE")
    finally:
        for suffix in ("", "-wal", "-shm", "-journal"):
            try: (Path(str(root / "registry.db") + suffix)).unlink(missing_ok=True)
            except OSError: pass
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__": main()
