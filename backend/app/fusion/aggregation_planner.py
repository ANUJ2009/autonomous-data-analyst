from __future__ import annotations

from typing import Any

import pandas as pd

from app.fusion.fusion_service import FusionService, JoinSpec
from app.fusion.integrity import FusionIntegrityEngine


class FusionAggregationPlanner:
    """Suggests grain-preserving pre-aggregation for risky fusion joins.

    This planner is advisory only. It never mutates source data and never executes
    an aggregation or join. A recommendation is safe only after the operator
    confirms that the proposed grouping matches the business grain.
    """

    @staticmethod
    def _metric_columns(df: pd.DataFrame) -> list[str]:
        hinted = FusionIntegrityEngine._metric_columns(df)
        if hinted:
            return hinted
        # Some legitimate business measures have neutral names (for example
        # ``target`` or ``score``).  For planning only, retain numeric columns
        # that do not look like identifiers.
        out = []
        for c in df.columns:
            if not pd.api.types.is_numeric_dtype(df[c]):
                continue
            n = str(c).strip().lower().replace(" ", "_")
            if n in {"id", "key"} or n.endswith("_id") or n.endswith("_key") or n.endswith("id"):
                continue
            out.append(str(c))
        return out

    @classmethod
    def plan(
        cls,
        source_ids: list[str],
        joins: list[dict[str, Any]],
        service: FusionService | None = None,
    ) -> dict[str, Any]:
        service = service or FusionService()
        if len(source_ids) < 2:
            raise ValueError("At least two sources are required.")
        if not joins:
            raise ValueError("Provide at least one join specification.")

        integrity = FusionIntegrityEngine.assess(source_ids, joins, service)
        frames: dict[str, pd.DataFrame] = {}
        names: dict[str, str] = {}
        for sid in source_ids:
            frames[sid], names[sid] = service.load_source(sid)

        proposals: list[dict[str, Any]] = []
        for idx, join in enumerate(joins):
            left_id = str(join.get("left_source_id") or source_ids[0])
            right_id = str(join.get("right_source_id") or source_ids[1])
            lk = str(join.get("left_key") or "")
            rk = str(join.get("right_key") or "")
            left = frames.get(left_id)
            right = frames.get(right_id)
            if left is None or right is None or lk not in left.columns or rk not in right.columns:
                continue

            validation = service.validate_join(left, right, JoinSpec(left_id, right_id, lk, rk, str(join.get("how", "left")).lower()))
            risky = validation["relationship"] == "many-to-many" or not validation["right_unique"] or not validation["left_unique"]
            if not risky:
                continue

            left_metrics = cls._metric_columns(left)
            right_metrics = cls._metric_columns(right)

            # A grouping by the actual join key is the minimal structural repair
            # that removes duplicate key rows. It is intentionally presented as a
            # candidate, not as a business-approved grain.
            if not validation["left_unique"] and left_metrics:
                proposals.append({
                    "join_number": idx + 1,
                    "source_id": left_id,
                    "source_name": names[left_id],
                    "side": "left",
                    "group_by": [lk],
                    "metrics": left_metrics[:20],
                    "current_rows": int(len(left)),
                    "expected_rows_after_grouping": int(left[lk].nunique(dropna=True)),
                    "reason": "Left-side keys repeat, so source metrics can be duplicated by the join.",
                    "aggregation": "sum numeric business metrics by the join key",
                    "requires_business_grain_confirmation": True,
                })
            if not validation["right_unique"] and right_metrics:
                proposals.append({
                    "join_number": idx + 1,
                    "source_id": right_id,
                    "source_name": names[right_id],
                    "side": "right",
                    "group_by": [rk],
                    "metrics": right_metrics[:20],
                    "current_rows": int(len(right)),
                    "expected_rows_after_grouping": int(right[rk].nunique(dropna=True)),
                    "reason": "Right-side keys repeat, so source metrics can be duplicated by the join.",
                    "aggregation": "sum numeric business metrics by the join key",
                    "requires_business_grain_confirmation": True,
                })

        severity = integrity.get("severity", "safe")
        return {
            "version": "1.0",
            "severity": severity,
            "safe_for_direct_metric_aggregation": bool(integrity.get("safe_for_direct_metric_aggregation")),
            "proposals": proposals,
            "proposal_count": len(proposals),
            "recommendation": (
                "No pre-aggregation is structurally required by the selected joins."
                if not proposals else
                "Before joining, consider aggregating each repeated-key source to the proposed join-key grain, then validate that this matches the intended business grain."
            ),
            "guardrail": "Advisory only: no source data is changed and no aggregation is executed automatically.",
        }
