from __future__ import annotations
from typing import Any
import pandas as pd


def _first(roles: dict, key: str):
    vals = roles.get(key) or []
    return vals[0] if vals else None


def _score_component(name: str, score: float, reason: str) -> dict[str, Any]:
    return {"name": name, "score": round(max(0, min(100, score)), 1), "reason": reason}


def calculate_business_health(kpis: dict, quality: dict, anomalies: dict, insights: list[dict] | None = None) -> dict[str, Any]:
    components: list[dict[str, Any]] = []
    qscore = float((quality.get("quality_score") or {}).get("score", 70) or 70)
    components.append(_score_component("Data quality", qscore, f"Quality score is {qscore:.0f}/100."))

    critical = int(anomalies.get("critical_count", 0) or 0)
    warning = int(anomalies.get("warning_count", 0) or 0)
    anomaly_score = max(0, 100 - critical * 25 - warning * 10)
    components.append(_score_component("Stability", anomaly_score, f"{critical} critical and {warning} warning anomaly signal(s)."))

    margin = kpis.get("margin_percent")
    if margin is None:
        margin_score = 60
        margin_reason = "Margin could not be calculated from the available fields."
    else:
        # Dataset-relative heuristic, not an industry benchmark.
        margin_score = 50 + max(-50, min(50, float(margin) * 2))
        margin_reason = f"Observed margin is {float(margin):.1f}%; score uses a transparent dataset-relative heuristic, not an industry benchmark."
    components.append(_score_component("Margin signal", margin_score, margin_reason))

    revenue = kpis.get("revenue")
    profit = kpis.get("profit")
    if revenue is not None and profit is not None and revenue != 0:
        profitability_score = max(0, min(100, 50 + (float(profit) / abs(float(revenue))) * 200))
        profitability_reason = "Profitability signal is derived from observed profit relative to revenue."
    else:
        profitability_score = 60
        profitability_reason = "Profitability signal is limited because revenue/profit are unavailable."
    components.append(_score_component("Profitability", profitability_score, profitability_reason))

    overall = round(sum(c["score"] for c in components) / len(components), 1)
    if overall >= 80:
        status = "healthy"
        headline = "Business signals are broadly healthy."
    elif overall >= 60:
        status = "watch"
        headline = "Business signals are mixed; monitor the highlighted risks."
    elif overall >= 40:
        status = "at_risk"
        headline = "Several business signals need management attention."
    else:
        status = "critical"
        headline = "Multiple business signals indicate elevated risk."

    strengths = sorted(components, key=lambda x: x["score"], reverse=True)[:2]
    risks = sorted(components, key=lambda x: x["score"])[:2]
    priorities = [r["name"] for r in risks if r["score"] < 70]
    if not priorities:
        priorities = [risks[0]["name"]]

    return {
        "score": overall,
        "status": status,
        "headline": headline,
        "components": components,
        "strengths": [{"name": x["name"], "score": x["score"]} for x in strengths],
        "risk_areas": [{"name": x["name"], "score": x["score"], "reason": x["reason"]} for x in risks],
        "priorities": priorities,
        "methodology": [
            "Overall score is the simple average of four transparent component scores.",
            "Data quality uses the existing 0–100 quality score.",
            "Stability penalizes detected critical/warning anomaly signals.",
            "Margin and profitability are dataset-relative signals, not industry benchmarks.",
            "The health score is a decision-support signal, not a financial or operational certification.",
        ],
    }


def build_executive_summary(health: dict[str, Any], kpis: dict, anomalies: dict, insights: list[dict] | None = None) -> dict[str, Any]:
    score = health.get("score")
    revenue = kpis.get("revenue")
    profit = kpis.get("profit")
    margin = kpis.get("margin_percent")
    parts = []
    if revenue is not None:
        parts.append(f"Revenue is ₹{float(revenue):,.0f}.")
    if profit is not None:
        parts.append(f"Profit is ₹{float(profit):,.0f}.")
    if margin is not None:
        parts.append(f"Observed margin is {float(margin):.1f}%.")
    parts.append(f"Business health score is {score:.1f}/100 ({health.get('status')}).")
    if anomalies.get("alert_count", 0):
        parts.append(f"The system flagged {anomalies.get('alert_count')} anomaly signal(s) for investigation.")
    else:
        parts.append("No anomaly signals were detected by the current rules.")
    return {
        "summary": " ".join(parts),
        "strengths": health.get("strengths", []),
        "risk_areas": health.get("risk_areas", []),
        "priorities": health.get("priorities", []),
    }
