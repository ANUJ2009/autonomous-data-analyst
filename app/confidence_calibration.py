from __future__ import annotations
from typing import Any
import math


def _walk(obj: Any):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


def _min_p_value(result: dict[str, Any]) -> float | None:
    vals: list[float] = []
    for node in _walk(result.get("evidence")):
        if isinstance(node, dict):
            for key in ("p_value", "pvalue", "p"):
                value = node.get(key)
                if isinstance(value, (int, float)) and math.isfinite(float(value)):
                    vals.append(float(value))
    return min(vals) if vals else None


def calibrate_confidence(confidence: dict[str, Any], result: dict[str, Any], df) -> dict[str, Any]:
    """Apply conservative, intent-aware caps to explainable confidence.

    The output is still a heuristic score, not a probability. Calibration prevents
    small samples, weak data quality, non-significant statistics, and observational
    root-cause claims from being presented with unjustifiably high confidence.
    """
    raw = float(confidence.get("score", 0.0) or 0.0)
    raw = max(0.0, min(0.99, raw))
    intent = str(result.get("intent") or result.get("agent", {}).get("intent") or "").lower()
    if intent == "root_cause_investigation":
        intent = "root_cause"

    caps: list[dict[str, Any]] = []
    adjustments: list[str] = []
    n = int(len(df)) if df is not None else 0
    if n < 10:
        caps.append({"cap": 0.68, "reason": "fewer than 10 rows provide limited sample coverage"})
    elif n < 30:
        caps.append({"cap": 0.78, "reason": "fewer than 30 rows provide limited sample coverage"})
    elif n < 100:
        caps.append({"cap": 0.90, "reason": "sample is below the 100-row strong-coverage threshold"})

    dq = confidence.get("dimensions", {}).get("data_quality", {}).get("score")
    if isinstance(dq, (int, float)):
        if dq < 0.60:
            caps.append({"cap": 0.65, "reason": "data quality is materially degraded"})
        elif dq < 0.80:
            caps.append({"cap": 0.82, "reason": "data quality is below a strong-confidence level"})

    cov = confidence.get("dimensions", {}).get("sample_coverage", {}).get("score")
    if isinstance(cov, (int, float)) and cov < 0.55:
        caps.append({"cap": 0.72, "reason": "observed sample coverage is limited"})

    p = _min_p_value(result)
    if p is not None and p >= 0.05:
        caps.append({"cap": 0.72, "reason": f"minimum reported p-value is not conventionally significant (p={p:.4f})"})

    if intent == "root_cause":
        caps.append({"cap": 0.78, "reason": "root-cause output is observational and cannot establish causality"})
    elif intent == "relationship":
        caps.append({"cap": 0.82, "reason": "relationship evidence establishes association, not causation"})

    calibrated = min([raw] + [float(x["cap"]) for x in caps])
    calibrated = max(0.0, min(0.99, calibrated))
    if calibrated < raw - 1e-9:
        for item in caps:
            if raw > float(item["cap"]):
                adjustments.append(f"capped at {item['cap']:.2f}: {item['reason']}")

    if calibrated >= 0.85:
        level = "high"
    elif calibrated >= 0.65:
        level = "medium"
    else:
        level = "low"

    uncertainty = list(confidence.get("uncertainty") or [])
    for item in caps:
        reason = item["reason"]
        if reason not in uncertainty:
            uncertainty.append(reason)

    next_evidence: list[str] = []
    if n < 30:
        next_evidence.append("add more observations to improve sample coverage")
    if intent in {"root_cause", "relationship"}:
        next_evidence.append("add controlled or external business evidence before treating observed patterns as causal")
    if p is not None and p >= 0.05:
        next_evidence.append("collect more data or use a more appropriate statistical test before making a strong significance claim")
    if not next_evidence:
        next_evidence.append("continue validating against future runs and source changes")

    calibrated_result = dict(confidence)
    calibrated_result["raw_score"] = round(raw, 2)
    calibrated_result["score"] = round(calibrated, 2)
    calibrated_result["level"] = level
    calibrated_result["label"] = f"{level.title()} confidence"
    calibrated_result["uncertainty"] = sorted(set(uncertainty))
    calibrated_result["calibration"] = {
        "raw_score": round(raw, 2),
        "calibrated_score": round(calibrated, 2),
        "adjusted": bool(adjustments),
        "adjustments": adjustments,
        "caps_considered": caps,
        "intent": intent,
        "sample_rows": n,
        "minimum_p_value": round(p, 6) if p is not None else None,
        "policy": "conservative_intent_aware_caps; score is not a probability",
        "recommended_next_evidence": next_evidence,
    }
    calibrated_result["method"] = str(confidence.get("method", "")) + " Calibration then applies conservative intent- and evidence-aware caps; score is not a probability."
    return calibrated_result
