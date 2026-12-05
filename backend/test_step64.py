from __future__ import annotations

import io
import shutil
import tempfile
from pathlib import Path

import pandas as pd

from app.fusion.fusion_service import FusionService
from app.fusion.join_guardrails import JoinGuardrailEngine
from app.fusion.multi_dataset_workspace import MultiDatasetWorkspace


def csv_bytes(df: pd.DataFrame) -> bytes:
    b = io.BytesIO(); df.to_csv(b, index=False); return b.getvalue()


def main():
    root = Path(tempfile.mkdtemp(prefix="step64_"))
    try:
        db = root / "registry.db"; storage = root / "source_uploads"
        left = pd.DataFrame({"order_id":[1,2,3], "category":["A","B","A"], "revenue":[10,20,30]})
        right = pd.DataFrame({"category":["A","A","B"], "target":[100,200,300]})
        ws = MultiDatasetWorkspace(db, storage).register_files([("orders.csv", csv_bytes(left)), ("targets.csv", csv_bytes(right))])
        ids = [x["source_id"] for x in ws["workspace"]["datasets"]]
        f = FusionService(db)
        profile = f.profile(ids)
        cand = next(c for pair in profile["join_candidates"] for c in pair["candidates"] if c["left_key"] == "category" and c["right_key"] == "category")
        pair = next(pair for pair in profile["join_candidates"] if pair["left_source_id"] == ids[0] and pair["right_source_id"] == ids[1])
        row = {**cand, "left_source_id": pair["left_source_id"], "right_source_id": pair["right_source_id"], "how":"left"}
        preview = f.preview(ids, [row])
        g = preview["steps"][0]["guardrail"]
        assert g["relationship"] == "many-to-many"
        assert g["requires_approval"] is True
        assert g["severity"] == "critical"
        assert preview["rows"] == 5
        try:
            f.analyze(ids, [row])
        except ValueError as exc:
            assert "requires explicit approval" in str(exc)
        else:
            raise AssertionError("Risky join executed without approval")
        # Direct engine checks for safe many-to-one and warning row growth.
        safe = JoinGuardrailEngine.evaluate({"left_rows":3,"right_rows":2,"left_unique":False,"right_unique":True,"left_unique_keys":3,"right_unique_keys":2,"overlap_keys":2,"unmatched_left_keys":1,"unmatched_right_keys":0,"relationship":"many-to-one"}, 3)
        assert safe["requires_approval"] is False
        warning = JoinGuardrailEngine.evaluate({"left_rows":10,"right_rows":10,"left_unique_keys":10,"right_unique_keys":5,"unmatched_left_keys":0,"unmatched_right_keys":0,"relationship":"one-to-many"}, 15)
        assert warning["severity"] == "warning"
    finally:
        for suffix in ("", "-wal", "-shm", "-journal"):
            try: (Path(str(root/"registry.db") + suffix)).unlink(missing_ok=True)
            except OSError: pass
        shutil.rmtree(root, ignore_errors=True)
    print("=== STEP 64 JOIN SAFETY & CARDINALITY TEST: PASS ===")
    print("Cardinality classification: PASS")
    print("Many-to-many risk detection: PASS")
    print("Row multiplication guardrail: PASS")
    print("Explicit approval gate: PASS")
    print("Safe many-to-one join: PASS")
    print("External side effects: NONE")


if __name__ == "__main__": main()
