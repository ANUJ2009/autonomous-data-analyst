from __future__ import annotations
import re
from typing import Any
import pandas as pd


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9_ ]+", " ", str(text).lower()).strip()


def select_tools(question: str, plan: dict[str, Any], df: pd.DataFrame | None = None, source_ids: list[str] | None = None) -> dict[str, Any]:
    """Choose the smallest safe set of deterministic tools needed for a question."""
    df = df if df is not None else pd.DataFrame()
    q = _norm(question)
    intent = str(plan.get("intent") or "general_analytics")
    tools: list[dict[str, Any]] = []

    def add(name: str, purpose: str, required: bool = True):
        tools.append({"tool": name, "purpose": purpose, "required": required})

    if intent == "entity_reasoning":
        add("relationship_graph", "Use evidence-backed source relationships to identify the join path.")
        add("entity_qa", "Join connected entities and answer the requested activity/ranking/filter.")
    elif intent == "root_cause":
        add("semantic_mapper", "Resolve the target business metric and relevant dimensions.")
        add("root_cause_investigation", "Compare periods and decompose observed movement by segments.")
        add("data_quality", "Check quality context before interpreting the movement.", required=False)
    elif intent == "trend":
        add("semantic_mapper", "Resolve time dimension and metric.")
        add("eda", "Build the comparable time-series aggregation.")
        add("visualization", "Produce a trend chart when the result supports one.", required=False)
    elif intent == "comparison":
        add("semantic_mapper", "Resolve comparison groups and metric.")
        add("question_engine", "Calculate like-for-like group metrics and differences.")
        add("visualization", "Produce a comparison chart when useful.", required=False)
    elif intent == "relationship":
        add("semantic_mapper", "Resolve numeric variables and requested relationship.")
        add("statistics", "Calculate association and significance evidence.")
        add("visualization", "Produce a relationship visualization when useful.", required=False)
    elif intent == "ranking":
        add("semantic_mapper", "Resolve ranking metric and dimension.")
        add("question_engine", "Aggregate and rank the requested dimension.")
        add("visualization", "Produce a ranking chart when useful.", required=False)
    elif intent == "aggregate":
        add("semantic_mapper", "Resolve the requested metric.")
        add("question_engine", "Calculate the requested total or average.")
    else:
        add("semantic_mapper", "Map the natural-language request to available business fields.")
        add("question_engine", "Execute the lowest-risk deterministic analysis available.")

    # Cross-cutting validation is always selected; this is a planning decision, not an extra analysis.
    add("evidence_validator", "Verify that the answer is grounded and contains usable evidence.")

    names = [x["tool"] for x in tools]
    reasons = []
    if source_ids and len(source_ids) >= 2:
        reasons.append("registered source context is available")
    if not df.empty:
        reasons.append(f"dataset has {len(df)} rows and {len(df.columns)} columns")
    reasons.append(f"intent={intent}")
    return {
        "selected_tools": tools,
        "tool_order": names,
        "selection_policy": "minimal-safe-deterministic-toolset",
        "selection_reason": "; ".join(reasons),
    }
