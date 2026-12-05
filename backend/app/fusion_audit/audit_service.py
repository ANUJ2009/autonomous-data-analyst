from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class FusionGovernanceAudit:
    """Build a single auditable decision record across fusion safety stages."""

    def __init__(self, output_root: str | Path = "output/fusion_audits"):
        self.output_root = Path(output_root)

    @staticmethod
    def _fingerprint(value: Any) -> str:
        raw = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def build(self, *, source_ids: list[str], joins: list[dict[str, Any]], integrity: dict[str, Any], aggregation_plan: dict[str, Any], run_id: str | None = None, post_validation: dict[str, Any] | None = None) -> dict[str, Any]:
        if len(source_ids) < 2:
            raise ValueError("At least two source IDs are required.")
        if not joins:
            raise ValueError("At least one join is required.")

        integrity_severity = str(integrity.get("severity", "unknown")).lower()
        proposals = aggregation_plan.get("proposals") or []
        post = post_validation or {}
        post_status = str(post.get("status", "not_run"))
        failures = int(post.get("failed_checks", 0) or 0)
        warnings = int(post.get("warning_checks", 0) or 0)

        controls = [
            {"control": "integrity_gate", "status": "PASS" if integrity_severity in {"safe", "warning", "critical"} else "WARN", "detail": f"Integrity severity: {integrity_severity}"},
            {"control": "safe_aggregation_plan", "status": "PASS" if proposals or integrity_severity != "critical" else "WARN", "detail": f"Pre-aggregation proposals: {len(proposals)}"},
            {"control": "post_fusion_validation", "status": "PASS" if post_status == "validated" and failures == 0 else "WARN" if post_status == "not_run" else "FAIL", "detail": f"Validation status: {post_status}; failures={failures}; warnings={warnings}"},
            {"control": "external_side_effects", "status": "PASS", "detail": "Audit generation performs no external side effects."},
        ]
        if any(c["status"] == "FAIL" for c in controls):
            decision = "blocked"
        elif integrity_severity == "critical" or proposals or warnings:
            decision = "review_required"
        else:
            decision = "approved_for_downstream_analysis"

        audit_id = "fa_" + self._fingerprint({"sources": source_ids, "joins": joins, "run_id": run_id, "time": datetime.now(timezone.utc).isoformat()})[:16]
        record = {
            "audit_id": audit_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "source_ids": list(dict.fromkeys(source_ids)),
            "joins": joins,
            "fusion_run_id": run_id,
            "decision": decision,
            "controls": controls,
            "integrity": {
                "severity": integrity_severity,
                "safe_for_direct_metric_aggregation": bool(integrity.get("safe_for_direct_metric_aggregation", False)),
                "final_rows": integrity.get("final_rows"),
                "metric_risk_count": len(integrity.get("metric_risks") or []),
            },
            "aggregation": {
                "severity": aggregation_plan.get("severity"),
                "proposal_count": len(proposals),
                "proposals": proposals,
            },
            "post_validation": {
                "status": post_status,
                "failed_checks": failures,
                "warning_checks": warnings,
                "severity": post.get("severity"),
            },
            "guardrails": [
                "No source data is mutated by this audit.",
                "A review-required decision must not be interpreted as permission to aggregate duplicated metrics.",
                "Correlation, joins, and observed movement do not establish causality.",
            ],
        }
        self.output_root.mkdir(parents=True, exist_ok=True)
        path = self.output_root / f"{audit_id}.json"
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        record["artifact"] = str(path)
        return record
