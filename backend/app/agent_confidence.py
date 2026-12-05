from __future__ import annotations
from typing import Any
import math
import pandas as pd


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, float(x)))


def _walk(obj: Any):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


def _row_quality(df: pd.DataFrame) -> tuple[float, dict[str, Any], list[str]]:
    n = int(len(df))
    if n == 0:
        return 0.0, {"rows": 0, "columns": int(len(df.columns)), "missing_ratio": None, "duplicate_rows": 0}, ["no row-level dataset available"]
    total = max(1, n * max(1, len(df.columns)))
    missing_ratio = float(df.isna().sum().sum()) / total
    duplicate_rows = int(df.duplicated().sum())
    score = 1.0
    notes: list[str] = []
    if missing_ratio > 0.10:
        score -= 0.35
        notes.append(f"missing data ratio is {missing_ratio:.1%}")
    elif missing_ratio > 0.02:
        score -= 0.15
        notes.append(f"some missing data is present ({missing_ratio:.1%})")
    if duplicate_rows > 0:
        score -= min(0.25, duplicate_rows / max(1, n))
        notes.append(f"{duplicate_rows} duplicate row(s) detected")
    return _clamp(score), {"rows": n, "columns": int(len(df.columns)), "missing_ratio": round(missing_ratio, 4), "duplicate_rows": duplicate_rows}, notes


def _sample_coverage(df: pd.DataFrame) -> tuple[float, dict[str, Any], list[str]]:
    n = int(len(df))
    if n >= 100:
        base = 0.95
    elif n >= 30:
        base = 0.75
    elif n >= 10:
        base = 0.55
    elif n > 0:
        base = 0.30
    else:
        base = 0.0
    date_col = next((c for c in df.columns if str(c).lower() in {"order_date", "date", "timestamp", "created_at"}), None)
    unique_periods = None
    if date_col is not None and n:
        parsed = pd.to_datetime(df[date_col], errors="coerce")
        unique_periods = int(parsed.dt.to_period("M").nunique()) if parsed.notna().any() else 0
        if unique_periods >= 2:
            base += 0.05
    notes: list[str] = []
    if n < 30:
        notes.append("sample coverage is limited because the dataset is small")
    if unique_periods is not None and unique_periods < 2:
        notes.append("time coverage is limited to fewer than two observed monthly periods")
    return _clamp(base), {"rows": n, "date_column": date_col, "unique_months": unique_periods}, notes


def _statistical_strength(result: dict[str, Any]) -> tuple[float, dict[str, Any], list[str], list[str]]:
    evidence = result.get("evidence")
    intent = str(result.get("intent") or "").lower()
    pvals: list[float] = []
    quantified = False
    for node in _walk(evidence):
        for key in ("p_value", "pvalue", "p"):
            val = node.get(key) if isinstance(node, dict) else None
            if isinstance(val, (int, float)) and math.isfinite(float(val)):
                pvals.append(float(val))
        if isinstance(node, dict) and any(k in node for k in ("delta", "change", "percent_change", "contribution_percent", "total", "value")):
            quantified = True
    reasons: list[str] = []
    uncertainty: list[str] = []
    if pvals:
        p = min(pvals)
        if p < 0.01:
            score = 0.95; reasons.append(f"reported statistical evidence includes p={p:.4f}")
        elif p < 0.05:
            score = 0.85; reasons.append(f"reported statistical evidence includes p={p:.4f}")
        else:
            score = 0.55; uncertainty.append(f"reported statistical evidence is not conventionally significant (minimum p={p:.4f})")
    elif intent in {"ranking", "aggregate", "trend", "comparison", "entity", "entity_reasoning"}:
        score = 0.80; reasons.append("deterministic descriptive calculation supports the answer")
    elif intent in {"root_cause", "root_cause_investigation"}:
        score = 0.60 if quantified else 0.45
        reasons.append("observed movement is quantified" if quantified else "movement evidence is limited")
        uncertainty.append("observed contribution does not establish causation")
    elif intent == "relationship":
        score = 0.65; reasons.append("relationship analysis is evidence-backed")
        uncertainty.append("association does not establish causation")
    else:
        score = 0.50; uncertainty.append("statistical support is limited for this analytical intent")
    return _clamp(score), {"minimum_p_value": min(pvals) if pvals else None, "quantified": quantified, "intent": intent}, reasons, uncertainty


def _evidence_strength(result: dict[str, Any]) -> tuple[float, dict[str, Any], list[str], list[str]]:
    grounded = bool(result.get("grounded"))
    evidence = result.get("evidence")
    answer = str(result.get("answer") or "")
    if not grounded:
        return 0.20, {"grounded": False, "evidence_nodes": 0}, [], ["answer is not marked grounded"]
    nodes = list(_walk(evidence)) if evidence else []
    score = 0.55
    reasons = ["answer is marked grounded"]
    uncertainty: list[str] = []
    if evidence:
        score += 0.25
        reasons.append("supporting evidence is present")
    else:
        uncertainty.append("supporting evidence is missing or empty")
    if len(nodes) >= 5:
        score += 0.10
    if len(answer) >= 80:
        score += 0.05
    return _clamp(score), {"grounded": grounded, "evidence_nodes": len(nodes)}, reasons, uncertainty


def _source_reliability(result: dict[str, Any], df: pd.DataFrame) -> tuple[float, dict[str, Any], list[str], list[str]]:
    evidence = result.get("evidence")
    source_ids = result.get("source_ids") or result.get("sources") or []
    has_data = len(df) > 0
    source_count = len(source_ids) if isinstance(source_ids, list) else 1 if source_ids else 0
    score = 0.85 if has_data else 0.30
    reasons = ["answer is grounded in the analyzed dataset"] if has_data else []
    uncertainty: list[str] = []
    if source_count > 1:
        score += 0.05
        reasons.append("multiple registered sources contribute evidence")
    if isinstance(evidence, dict) and evidence.get("subquestions"):
        score += 0.05
        reasons.append("multi-step synthesis preserved sub-question evidence")
    if source_count == 0:
        uncertainty.append("source provenance is inferred from the active analyzed dataset")
    return _clamp(score), {"source_count": source_count, "active_dataset_rows": int(len(df))}, reasons, uncertainty


def assess_confidence(result: dict[str, Any], df: pd.DataFrame, question: str = "") -> dict[str, Any]:
    """Explainable evidence-quality confidence. Not a probability or guarantee."""
    ev_score, ev_meta, ev_reasons, ev_unc = _evidence_strength(result)
    cov_score, cov_meta, cov_unc = _sample_coverage(df)
    dq_score, dq_meta, dq_unc = _row_quality(df)
    st_score, st_meta, st_reasons, st_unc = _statistical_strength(result)
    sr_score, sr_meta, sr_reasons, sr_unc = _source_reliability(result, df)

    dimensions = {
        "evidence_strength": {"score": round(ev_score, 2), "weight": 0.30, "explanation": "Grounded status and amount of supporting evidence.", "details": ev_meta},
        "sample_coverage": {"score": round(cov_score, 2), "weight": 0.20, "explanation": "Row count and observed time coverage.", "details": cov_meta},
        "data_quality": {"score": round(dq_score, 2), "weight": 0.20, "explanation": "Missing-value and duplicate-row checks on the active dataset.", "details": dq_meta},
        "statistical_strength": {"score": round(st_score, 2), "weight": 0.15, "explanation": "Quantified analytical support and any reported statistical evidence.", "details": st_meta},
        "source_reliability": {"score": round(sr_score, 2), "weight": 0.15, "explanation": "How clearly the answer is tied to the analyzed source provenance.", "details": sr_meta},
    }
    score = sum(v["score"] * v["weight"] for v in dimensions.values())
    score = _clamp(score, 0.0, 0.99)
    if score >= 0.85:
        level = "high"
    elif score >= 0.65:
        level = "medium"
    else:
        level = "low"
    basis = ev_reasons + st_reasons + sr_reasons + ["confidence is explainable through five observable evidence-quality dimensions"]
    uncertainty = sorted(set(ev_unc + cov_unc + dq_unc + st_unc + sr_unc))
    return {
        "score": round(score, 2),
        "level": level,
        "label": f"{level.title()} confidence",
        "basis": basis,
        "uncertainty": uncertainty,
        "dimensions": dimensions,
        "method": "explainable weighted evidence-quality heuristic across evidence strength, sample coverage, data quality, statistical strength, and source reliability; not a probability or guarantee",
    }
