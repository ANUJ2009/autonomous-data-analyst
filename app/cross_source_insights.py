from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.planner.cross_source_autonomous import answer_autonomous_cross_source


def _load_run_context(run_id: str | None) -> dict[str, Any]:
    if not run_id:
        return {}
    path = Path("output") / "runs" / run_id / "analysis_result.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _fmt_number(value: Any) -> str:
    try:
        return f"{float(value):,.2f}"
    except Exception:
        return str(value)


def _kpi_context(run: dict[str, Any]) -> dict[str, Any]:
    kpis = run.get("kpis") or {}
    health = run.get("business_health") or {}
    summary = run.get("executive_summary") or {}
    insights = run.get("key_insights") or []
    compact_insights = []
    for item in insights[:3]:
        if isinstance(item, dict):
            compact_insights.append({
                "title": item.get("title"),
                "message": item.get("message"),
                "severity": item.get("severity"),
            })
    return {
        "available": bool(run),
        "run_id": run.get("run_id"),
        "dataset": run.get("dataset", {}),
        "kpis": kpis,
        "business_health": health,
        "executive_summary": summary,
        "top_insights": compact_insights,
    }


def build_unified_cross_source_insight(
    question: str,
    source_ids: list[str] | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Combine autonomous cross-source evidence with the normal business analysis context.

    Cross-source evidence remains the factual basis for the relationship answer. The normal
    run is used only as business context; it is never presented as causal evidence for the join.
    """
    cross = answer_autonomous_cross_source(question, source_ids, run_id)
    run = _load_run_context(run_id)
    context = _kpi_context(run)

    answer = str(cross.get("answer", "")).strip()
    kpis = context.get("kpis") or {}
    health = context.get("business_health") or {}
    health_score = health.get("score")
    revenue = kpis.get("revenue")
    profit = kpis.get("profit")
    margin = kpis.get("margin_pct")

    context_lines: list[str] = []
    if context["available"]:
        if revenue is not None:
            context_lines.append(f"Core dataset revenue is {_fmt_number(revenue)}.")
        if profit is not None:
            context_lines.append(f"Core dataset profit is {_fmt_number(profit)}.")
        if margin is not None:
            context_lines.append(f"Core dataset margin is {_fmt_number(margin)}%.")
        if health_score is not None:
            context_lines.append(f"Business health score is {_fmt_number(health_score)}/100.")

    if context_lines:
        unified_answer = answer + " " + " ".join(context_lines)
    else:
        unified_answer = answer

    recommendations = []
    if answer:
        recommendations.append({
            "priority": "medium",
            "action": "Use the cross-source leader as a prioritization signal, then inspect the underlying records before taking action.",
            "based_on": "cross_source_activity",
        })
    if context.get("available") and health_score is not None and float(health_score) < 70:
        recommendations.append({
            "priority": "high",
            "action": "Review the core dataset's health and data-quality signals before combining the cross-source finding with business decisions.",
            "based_on": "business_health",
        })
    elif context.get("available") and margin is not None and float(margin) < 10:
        recommendations.append({
            "priority": "medium",
            "action": "Compare the cross-source activity pattern with margin performance before prioritizing growth actions.",
            "based_on": "margin_context",
        })

    result = dict(cross)
    result["unified_business_insight"] = {
        "enabled": True,
        "answer": unified_answer,
        "cross_source_answer": answer,
        "business_context": context,
        "context_lines": context_lines,
        "recommendations": recommendations,
        "evidence_boundary": (
            "Cross-source evidence supports the connected-record finding. Core KPIs and health are contextual signals only; "
            "their combination does not establish causation."
        ),
        "tool_chain": [
            "cross_source_routing",
            "join_safety_validation",
            "cross_source_aggregation",
            "business_kpi_context",
            "insight_synthesis",
            "evidence_boundary_validation",
        ],
    }
    return result
