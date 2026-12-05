from __future__ import annotations

import re
from typing import Any
import pandas as pd


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9_ ]+", " ", str(text).lower()).strip()


def _metric(question: str, columns) -> str | None:
    q = _norm(question)
    aliases = {
        "revenue": ["revenue", "sales", "turnover"],
        "profit": ["profit", "earnings", "margin"],
        "quantity": ["quantity", "units", "volume"],
        "orders": ["orders", "order count", "number of orders"],
        "cost": ["cost", "expense", "expenses"],
    }
    cols = {str(c).lower(): c for c in columns}
    for name, words in aliases.items():
        if any(w in q for w in words):
            direct = next((c for c in columns if str(c).lower() == name), None)
            if direct is not None:
                return str(direct)
            fuzzy = next((c for c in columns if any(w in str(c).lower() for w in words)), None)
            if fuzzy is not None:
                return str(fuzzy)
    return None


def _columns(question: str, df: pd.DataFrame) -> list[str]:
    q = _norm(question)
    found = []
    for c in df.columns:
        n = _norm(c)
        if n and any(tok in q for tok in n.split() if len(tok) > 2):
            found.append(str(c))
    return found[:6]


def build_reasoning_plan(question: str, df: pd.DataFrame | None = None, entity_context: dict[str, Any] | None = None) -> dict[str, Any]:
    df = df if df is not None else pd.DataFrame()
    q = _norm(question)
    metric = _metric(question, df.columns)
    mentioned = _columns(question, df)

    if entity_context:
        intent = "entity_reasoning"
        steps = [
            {"step": 1, "action": "validate_entity_relationship", "reason": "Use the evidence-backed relationship between the connected entities."},
            {"step": 2, "action": "join_child_to_parent", "reason": "Resolve the foreign-key to primary-key relationship."},
            {"step": 3, "action": "aggregate_activity", "reason": "Compute observed activity at the requested parent dimension."},
            {"step": 4, "action": "rank_or_filter", "reason": "Apply the question's ranking or threshold constraint."},
            {"step": 5, "action": "validate_evidence", "reason": "Return the result with relationship and aggregation evidence."},
        ]
    elif any(x in q for x in ("why did", "why has", "why have", "what caused", "driver", "reason for")):
        intent = "root_cause"
        steps = [
            {"step": 1, "action": "identify_target_metric", "reason": "Determine the business metric named or implied by the question."},
            {"step": 2, "action": "compare_periods", "reason": "Quantify the observed movement between the available periods."},
            {"step": 3, "action": "decompose_by_segments", "reason": "Rank segment contributions to the observed movement."},
            {"step": 4, "action": "check_data_quality", "reason": "Check whether missingness or anomalies could affect interpretation."},
            {"step": 5, "action": "state_causality_guardrail", "reason": "Separate observed contribution from causal claims."},
        ]
    elif any(x in q for x in ("trend", "over time", "month by month", "monthly")):
        intent = "trend"
        steps = [
            {"step": 1, "action": "detect_time_dimension", "reason": "Find the best available date/time column."},
            {"step": 2, "action": "select_metric", "reason": "Use the requested metric or a semantic KPI candidate."},
            {"step": 3, "action": "aggregate_over_time", "reason": "Create a comparable time series."},
            {"step": 4, "action": "calculate_change", "reason": "Measure period-over-period movement."},
            {"step": 5, "action": "validate_evidence", "reason": "Return time-series evidence and chart metadata."},
        ]
    elif any(x in q for x in ("compare", "versus", " vs ")):
        intent = "comparison"
        steps = [
            {"step": 1, "action": "identify_comparison_groups", "reason": "Resolve the dimensions or named groups being compared."},
            {"step": 2, "action": "select_metric", "reason": "Use the requested metric or semantic KPI."},
            {"step": 3, "action": "aggregate_groups", "reason": "Calculate like-for-like group metrics."},
            {"step": 4, "action": "quantify_difference", "reason": "Report absolute and/or relative differences."},
            {"step": 5, "action": "validate_evidence", "reason": "Show the comparison values used for the answer."},
        ]
    elif any(x in q for x in ("correlation", "correlate", "relationship", "associated")):
        intent = "relationship"
        steps = [
            {"step": 1, "action": "select_numeric_variables", "reason": "Identify the requested numeric variables."},
            {"step": 2, "action": "check_sample_quality", "reason": "Check usable observations and missing values."},
            {"step": 3, "action": "calculate_association", "reason": "Run the appropriate statistical association test."},
            {"step": 4, "action": "assess_significance", "reason": "Report p-value/confidence information where available."},
            {"step": 5, "action": "state_causality_guardrail", "reason": "Association does not establish causation."},
        ]
    else:
        intent = "general_analytics"
        steps = [
            {"step": 1, "action": "parse_question", "reason": "Identify the requested analytical outcome."},
            {"step": 2, "action": "map_semantics", "reason": "Map words to available columns and business roles."},
            {"step": 3, "action": "select_analysis", "reason": "Choose the lowest-risk analysis that answers the question."},
            {"step": 4, "action": "execute", "reason": "Run the selected deterministic analysis engine."},
            {"step": 5, "action": "validate_and_explain", "reason": "Return evidence and communicate limitations."},
        ]

    return {
        "intent": intent,
        "metric": metric,
        "mentioned_columns": mentioned,
        "steps": steps,
        "planning_policy": "deterministic-evidence-first",
        "validation": ["data_available", "analysis_completed", "evidence_present", "causality_guardrail"],
    }
