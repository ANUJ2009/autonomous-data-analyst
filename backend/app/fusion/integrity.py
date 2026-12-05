from __future__ import annotations

from typing import Any

import pandas as pd

from app.fusion.fusion_service import FusionService


class FusionIntegrityEngine:
    """Assess whether a proposed fusion preserves metric grain and traceability."""

    METRIC_HINTS = (
        "revenue", "sales", "amount", "cost", "profit", "margin", "quantity",
        "units", "discount", "price", "value", "total"
    )
    ID_HINTS = ("id", "key", "code")

    @classmethod
    def _metric_columns(cls, df: pd.DataFrame) -> list[str]:
        out: list[str] = []
        for c in df.columns:
            if not pd.api.types.is_numeric_dtype(df[c]):
                continue
            n = str(c).strip().lower().replace(" ", "_")
            if any(h in n for h in cls.METRIC_HINTS) and not any(n == h or n.endswith("_" + h) for h in cls.ID_HINTS):
                out.append(str(c))
        return out

    @classmethod
    def assess(cls, source_ids: list[str], joins: list[dict[str, Any]], service: FusionService | None = None) -> dict[str, Any]:
        service = service or FusionService()
        profile = service.profile(source_ids)
        preview = service.preview(source_ids, joins)
        steps = []
        metric_risks: list[dict[str, Any]] = []

        frames: dict[str, pd.DataFrame] = {}
        names: dict[str, str] = {}
        for sid in source_ids:
            frame, name = service.load_source(sid)
            frames[sid] = frame
            names[sid] = name

        current_id = source_ids[0]
        current = frames[current_id].copy()
        for raw, pstep in zip(joins, preview.get("steps", [])):
            right_id = raw.get("right_source_id")
            right = frames[right_id]
            left_metrics = cls._metric_columns(current)
            before = len(current)
            after = int(pstep.get("rows_after", before))
            multiplier = round(after / before, 4) if before else 0.0
            relationship = pstep.get("validation", {}).get("relationship", "unknown")

            # A metric originating on the left side is duplicated whenever the
            # current grain expands.  This is a structural warning, not a causal claim.
            if multiplier > 1.0 and left_metrics:
                for metric in left_metrics[:20]:
                    before_sum = float(pd.to_numeric(current[metric], errors="coerce").fillna(0).sum())
                    # Estimate the joined sum from the actual preview sample is not
                    # sufficient, so report the structural duplication risk instead.
                    metric_risks.append({
                        "source_id": current_id,
                        "source_name": names[current_id],
                        "metric": metric,
                        "relationship": relationship,
                        "rows_before": before,
                        "rows_after": after,
                        "row_multiplier": multiplier,
                        "risk": "critical" if multiplier > 1.5 or relationship == "many-to-many" else "warning",
                        "baseline_sum": round(before_sum, 6),
                        "reason": "Rows at the current metric grain can repeat after this join; aggregate this metric only after restoring its intended grain."
                    })

            steps.append({
                "left_source_id": pstep.get("left_source_id"),
                "right_source_id": right_id,
                "left_key": pstep.get("left_key"),
                "right_key": pstep.get("right_key"),
                "relationship": relationship,
                "rows_before": before,
                "rows_after": after,
                "row_multiplier": multiplier,
                "left_metric_columns": left_metrics,
                "guardrail": pstep.get("guardrail", {}),
            })

            # Recreate the current fused frame so the next step is assessed at the
            # actual grain.  Reuse FusionService's validated join semantics.
            spec = {
                "left_source_id": raw.get("left_source_id") or current_id,
                "right_source_id": right_id,
                "left_key": str(raw.get("left_key", "")),
                "right_key": str(raw.get("right_key", "")),
                "how": str(raw.get("how", "left")).lower(),
            }
            overlap_cols = [c for c in right.columns if c != spec["right_key"] and c in current.columns]
            rename_map = {c: f"{names[right_id]}__{c}" for c in overlap_cols}
            right2 = right.rename(columns=rename_map)
            right_key = rename_map.get(spec["right_key"], spec["right_key"])
            current = current.merge(right2, left_on=spec["left_key"], right_on=right_key, how=spec["how"], suffixes=("", "__dup"))
            current_id = "fused"

        critical = sum(1 for x in metric_risks if x["risk"] == "critical")
        warning = sum(1 for x in metric_risks if x["risk"] == "warning")
        safe = critical == 0 and warning == 0
        recommendation = (
            "Fusion preserves the observed metric grain; normal aggregation is acceptable subject to business semantics."
            if safe else
            "Do not aggregate duplicated source metrics directly on the fused rows. Validate the intended grain or aggregate each source before joining."
        )
        return {
            "safe_for_direct_metric_aggregation": safe,
            "severity": "safe" if safe else "critical" if critical else "warning",
            "steps": steps,
            "metric_risks": metric_risks,
            "critical_metric_risks": critical,
            "warning_metric_risks": warning,
            "final_rows": int(preview.get("rows", len(current))),
            "final_columns": int(preview.get("columns", len(current.columns))),
            "recommendation": recommendation,
            "provenance": {
                "source_ids": source_ids,
                "source_names": names,
                "join_count": len(joins),
                "relationship_candidates_reviewed": sum(len(p.get("candidates", [])) for p in profile.get("join_candidates", [])),
            },
        }
