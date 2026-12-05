from __future__ import annotations

from typing import Any


class JoinGuardrailEngine:
    """Deterministic safety checks for cross-source joins.

    The engine does not decide business truth. It evaluates join cardinality,
    unmatched-key exposure, and observed row multiplication before fusion.
    Risky joins require explicit operator approval at execution time.
    """

    @staticmethod
    def evaluate(validation: dict[str, Any], rows_after: int | None = None) -> dict[str, Any]:
        left_rows = max(int(validation.get("left_rows", 0)), 0)
        right_rows = max(int(validation.get("right_rows", 0)), 0)
        after = int(rows_after) if rows_after is not None else None
        relationship = str(validation.get("relationship", "unknown"))
        unmatched_left = int(validation.get("unmatched_left_keys", 0))
        unmatched_right = int(validation.get("unmatched_right_keys", 0))
        left_keys = max(int(validation.get("left_unique_keys", 0)), 1)
        right_keys = max(int(validation.get("right_unique_keys", 0)), 1)

        multiplier = round(after / left_rows, 3) if after is not None and left_rows else None
        left_unmatched_rate = round(unmatched_left / left_keys, 3) if left_keys else 0.0
        right_unmatched_rate = round(unmatched_right / right_keys, 3) if right_keys else 0.0

        findings: list[dict[str, Any]] = []
        severity = "safe"
        requires_approval = False

        if relationship == "many-to-many":
            severity = "critical"
            requires_approval = True
            findings.append({
                "code": "many_to_many",
                "severity": "critical",
                "message": "Many-to-many join can multiply rows and distort totals.",
            })

        if multiplier is not None and multiplier > 2.0:
            severity = "critical" if severity != "critical" else severity
            requires_approval = True
            findings.append({
                "code": "row_explosion",
                "severity": "critical",
                "message": f"Observed output is {multiplier:.2f}× the left-side row count.",
            })
        elif multiplier is not None and multiplier > 1.25:
            if severity == "safe":
                severity = "warning"
            findings.append({
                "code": "row_growth",
                "severity": "warning",
                "message": f"Observed output is {multiplier:.2f}× the left-side row count.",
            })

        if left_unmatched_rate > 0.20:
            if severity == "safe":
                severity = "warning"
            findings.append({
                "code": "unmatched_left",
                "severity": "warning",
                "message": f"{left_unmatched_rate:.1%} of left join keys have no match on the right.",
            })
        if right_unmatched_rate > 0.20:
            if severity == "safe":
                severity = "warning"
            findings.append({
                "code": "unmatched_right",
                "severity": "warning",
                "message": f"{right_unmatched_rate:.1%} of right join keys have no match on the left.",
            })

        if relationship == "many-to-one" and not any(f["code"] == "row_explosion" for f in findings):
            recommendation = "Safe for a left join when preserving the left-side grain; verify unmatched keys."
        elif relationship == "one-to-one":
            recommendation = "Low-risk join; key uniqueness is preserved on both sides."
        elif relationship == "one-to-many":
            recommendation = "Potential row expansion; confirm that the left-side grain should repeat."
        elif relationship == "many-to-many":
            recommendation = "Do not execute silently; validate intended grain and approve explicitly if multiplication is intentional."
        else:
            recommendation = "Inspect key uniqueness and output grain before execution."

        return {
            "status": "approval_required" if requires_approval else severity,
            "severity": severity,
            "requires_approval": requires_approval,
            "relationship": relationship,
            "row_multiplier": multiplier,
            "left_unmatched_rate": left_unmatched_rate,
            "right_unmatched_rate": right_unmatched_rate,
            "findings": findings,
            "recommendation": recommendation,
            "policy": "Risky joins are previewable but never execute without explicit approval.",
        }
