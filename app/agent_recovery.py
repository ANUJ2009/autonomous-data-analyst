from __future__ import annotations
import re
from typing import Any
import pandas as pd


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9_ ]+", " ", str(text).lower()).strip()


def _numeric_candidates(df: pd.DataFrame) -> list[str]:
    return [str(c) for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]


def diagnose_failure(exc: Exception, plan: dict[str, Any], df: pd.DataFrame, question: str) -> dict[str, Any]:
    msg = str(exc).lower()
    intent = plan.get("intent", "general")
    if intent == "root_cause" and any(x in msg for x in ("identify", "metric", "business metric")):
        nums = _numeric_candidates(df)
        if nums:
            return {"category": "missing_metric", "reason": f"Root-cause metric could not be resolved; numeric candidates are {nums[:5]}.", "candidates": nums}
    if intent in {"ranking", "aggregate", "trend", "comparison", "relationship"} and "could not" in msg:
        return {"category": "analysis_mapping", "reason": "The requested analysis mapping failed; an alternate numeric metric path may be safer.", "candidates": _numeric_candidates(df)}
    if "no run dataset" in msg or df.empty:
        return {"category": "missing_data", "reason": "No usable dataset is available, so an alternate analytical strategy would be unsafe.", "candidates": []}
    return {"category": "unknown", "reason": f"Failure was classified as non-recoverable without changing the analytical meaning: {exc}", "candidates": []}


def build_recovery_attempt(diagnosis: dict[str, Any], question: str, df: pd.DataFrame) -> dict[str, Any]:
    if diagnosis.get("category") == "missing_metric":
        candidates = diagnosis.get("candidates") or []
        q = _norm(question)
        # Prefer a semantically obvious KPI before arbitrary numeric columns.
        preferred = next((c for c in candidates if c.lower() in {"revenue", "sales", "profit", "cost", "quantity", "orders"}), None)
        metric = preferred or candidates[0] if candidates else None
        if metric and metric.lower() not in q:
            return {
                "action": "retry_with_question",
                "question": f"Why did {metric} change?",
                "reason": f"Retrying root-cause analysis with the strongest available numeric KPI candidate: {metric}.",
            }
    return {"action": "stop", "reason": "No safe alternate strategy could preserve the user's analytical intent."}
