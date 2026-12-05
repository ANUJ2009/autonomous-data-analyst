from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd


class FusionPostValidation:
    """Validate a completed fused run without changing its data."""

    def __init__(self, output_root: str | Path = "output/runs"):
        self.output_root = Path(output_root)

    def _run_dir(self, run_id: str) -> Path:
        if not run_id or any(part in run_id for part in ("..", "/", "\\")):
            raise ValueError("Invalid run_id.")
        return self.output_root / run_id

    def validate(self, run_id: str) -> dict[str, Any]:
        run_dir = self._run_dir(run_id)
        result_path = run_dir / "analysis_result.json"
        dataset_path = run_dir / "dataset.csv"
        if not result_path.exists():
            raise ValueError(f"Analysis result not found for run: {run_id}")
        if not dataset_path.exists():
            raise ValueError(f"Fused dataset snapshot not found for run: {run_id}")

        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ValueError(f"Could not read analysis result: {exc}") from exc

        fusion = result.get("fusion") or {}
        steps = fusion.get("steps") or []
        df = pd.read_csv(dataset_path)
        actual_rows = int(len(df))
        actual_columns = int(len(df.columns))
        expected_rows = fusion.get("rows")
        expected_columns = fusion.get("columns")

        checks: list[dict[str, Any]] = []
        def add(name: str, status: str, detail: str):
            checks.append({"name": name, "status": status, "detail": detail})

        if expected_rows is None or actual_rows == int(expected_rows):
            add("Row-count reconciliation", "PASS", f"Fused rows are {actual_rows}.")
        else:
            add("Row-count reconciliation", "FAIL", f"Recorded fusion rows {expected_rows}, snapshot has {actual_rows}.")

        if expected_columns is None or actual_columns == int(expected_columns):
            add("Column-count reconciliation", "PASS", f"Fused columns are {actual_columns}.")
        else:
            add("Column-count reconciliation", "FAIL", f"Recorded fusion columns {expected_columns}, snapshot has {actual_columns}.")

        null_cells = int(df.isna().sum().sum())
        add("Snapshot readability", "PASS", f"CSV snapshot loaded successfully with {actual_rows} rows and {actual_columns} columns.")
        add("Missing-value visibility", "INFO" if null_cells == 0 else "WARN", f"Snapshot contains {null_cells} missing cell(s); downstream analysis must respect them.")

        risky_steps = []
        max_multiplier = 1.0
        for step in steps:
            guard = step.get("guardrail") or {}
            multiplier = float(guard.get("row_multiplier", 1.0) or 1.0)
            max_multiplier = max(max_multiplier, multiplier)
            relationship = str((step.get("validation") or {}).get("relationship", "")).lower()
            if relationship == "many-to-many" or guard.get("requires_approval"):
                risky_steps.append({
                    "join": f"{step.get('left_key','')} ↔ {step.get('right_key','')}",
                    "relationship": relationship or "risky",
                    "row_multiplier": multiplier,
                    "rows_before": step.get("rows_before"),
                    "rows_after": step.get("rows_after"),
                })
        if risky_steps:
            add("Grain-risk provenance", "WARN", f"{len(risky_steps)} join step(s) were marked risky; preserve the intended grain before metric aggregation.")
        else:
            add("Grain-risk provenance", "PASS", "No risky join step was recorded.")

        metric_risks = []
        for step in steps:
            if str((step.get("validation") or {}).get("relationship", "")).lower() == "many-to-many":
                metric_risks.extend((step.get("guardrail") or {}).get("metric_columns", []) or [])
        # The exact metric list is not always stored by the executor, so derive a conservative
        # list from common numeric business columns when the join is many-to-many.
        if risky_steps:
            for col in df.select_dtypes(include="number").columns:
                low = str(col).lower()
                if any(token in low for token in ("revenue", "sales", "cost", "profit", "quantity", "discount", "amount")):
                    metric_risks.append(str(col))
        metric_risks = sorted(set(str(x) for x in metric_risks))
        if metric_risks:
            add("Metric aggregation guard", "WARN", "Potentially repeated business metrics: " + ", ".join(metric_risks[:12]) + ".")
        else:
            add("Metric aggregation guard", "PASS", "No duplicated business-metric risk was inferred from the recorded join steps.")

        digest = hashlib.sha256(dataset_path.read_bytes()).hexdigest()
        add("Snapshot fingerprint", "PASS", f"SHA-256 {digest[:16]}…")

        failed = sum(1 for c in checks if c["status"] == "FAIL")
        warnings = sum(1 for c in checks if c["status"] == "WARN")
        severity = "critical" if failed else "warning" if warnings else "safe"
        recommendation = (
            "Do not treat fused metric totals as additive until the intended business grain is restored."
            if warnings or failed else
            "Fused snapshot reconciles with its recorded execution metadata; normal downstream aggregation remains subject to business semantics."
        )
        return {
            "run_id": run_id,
            "status": "failed" if failed else "validated",
            "severity": severity,
            "actual_rows": actual_rows,
            "actual_columns": actual_columns,
            "recorded_rows": expected_rows,
            "recorded_columns": expected_columns,
            "max_row_multiplier": round(max_multiplier, 4),
            "risky_joins": risky_steps,
            "metric_risks": metric_risks,
            "checks": checks,
            "failed_checks": failed,
            "warning_checks": warnings,
            "recommendation": recommendation,
            "guardrail": "Validation is read-only; it never changes the fused dataset or reruns the join.",
            "snapshot": str(dataset_path),
        }
