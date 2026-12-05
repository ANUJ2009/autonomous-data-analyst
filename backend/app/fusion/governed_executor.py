from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.fusion.aggregation_planner import FusionAggregationPlanner
from app.fusion.fusion_service import FusionService
from app.fusion.integrity import FusionIntegrityEngine


class GovernedFusionExecutor:
    """Execute fusion only after explicit governance gates are satisfied."""

    def __init__(self, db_path: str = "output/registry.db", audit_path: str = "output/fusion_governance_audit.jsonl"):
        self.db_path = db_path
        self.audit_path = Path(audit_path)

    def _audit(self, event: dict[str, Any]) -> None:
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        row = {"timestamp": datetime.now(timezone.utc).isoformat(), **event}
        with self.audit_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def execute(
        self,
        source_ids: list[str],
        joins: list[dict[str, Any]],
        *,
        approve_execution: bool = False,
        acknowledge_grain_risk: bool = False,
        approve_risky_join: bool = False,
        name: str | None = None,
    ) -> dict[str, Any]:
        if not approve_execution:
            self._audit({"event": "blocked", "reason": "execution_not_approved"})
            raise ValueError("Governed fusion requires explicit execution approval.")

        fusion = FusionService(self.db_path)
        integrity = FusionIntegrityEngine.assess(source_ids, joins, fusion)
        plan = FusionAggregationPlanner.plan(source_ids, joins, fusion)
        critical = str(integrity.get("severity", "")).lower() == "critical"
        proposals = int(plan.get("proposal_count", 0))

        if (critical or proposals > 0) and not acknowledge_grain_risk:
            self._audit({
                "event": "blocked",
                "reason": "grain_risk_not_acknowledged",
                "severity": integrity.get("severity"),
                "proposal_count": proposals,
            })
            raise ValueError(
                "Fusion is blocked by the grain-safety gate. Review the integrity and pre-aggregation plan, "
                "then explicitly acknowledge the grain risk before execution."
            )

        self._audit({
            "event": "approved_execution",
            "severity": integrity.get("severity"),
            "proposal_count": proposals,
            "approve_risky_join": bool(approve_risky_join),
        })
        result = fusion.analyze(source_ids, joins, name, approve_risky_join=approve_risky_join)
        result["governance"] = {
            "status": "executed",
            "execution_approved": True,
            "grain_risk_acknowledged": bool(acknowledge_grain_risk),
            "integrity_severity": integrity.get("severity"),
            "pre_aggregation_proposals": proposals,
            "warning": (
                "Joined metrics may be duplicated at the fused grain; aggregate only after restoring the intended grain."
                if critical or proposals > 0 else None
            ),
        }
        return result
