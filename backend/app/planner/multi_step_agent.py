from __future__ import annotations

import re
from pathlib import Path
from typing import Any
import pandas as pd

from app.agent_memory import AgentMemory
from app.agent_nl import answer_agent_question, _classify
from app.agent_confidence import assess_confidence
from app.confidence_calibration import calibrate_confidence

_CUE = re.compile(r"^(?:which|what|who|why|how|show|identify|compare|tell me|where|when)\b", re.I)


def split_compound_question(question: str) -> list[str]:
    q = " ".join(str(question).strip().split())
    if not q:
        return []
    parts = re.split(r"\s*(?:;|\band\s+)\s*", q, flags=re.I)
    if len(parts) == 1:
        return [q]
    clauses: list[str] = [parts[0].strip()]
    for part in parts[1:]:
        part = part.strip()
        if not part:
            continue
        # Only split conjunctions when the next clause clearly starts a new analytical request.
        if _CUE.match(part):
            clauses.append(part)
        else:
            clauses[-1] = f"{clauses[-1]} and {part}".strip()
    return clauses or [q]


def _normalize_subquestion(clause: str, df: pd.DataFrame) -> str:
    n = clause.lower()
    if ("contributed most" in n or "contributed the most" in n or "drove the increase" in n) and "product" in n:
        if "revenue" in {str(c).lower() for c in df.columns}:
            return "Which product generated the highest revenue?"
    return clause.strip()


def build_multi_step_plan(question: str, df: pd.DataFrame) -> dict[str, Any]:
    clauses = [_normalize_subquestion(c, df) for c in split_compound_question(question)]
    steps = []
    for i, clause in enumerate(clauses, 1):
        intent = _classify(clause)
        steps.append({
            "step": i,
            "question": clause,
            "intent": intent,
            "action": "execute_subquestion",
            "reason": f"Solve sub-question {i} independently, then preserve its evidence for synthesis.",
        })
    return {
        "mode": "multi_step",
        "question": question,
        "subquestions": clauses,
        "steps": steps,
        "execution_policy": "dependency-aware-evidence-first",
        "validation": ["each_step_grounded", "each_step_has_evidence", "final_synthesis_grounded"],
    }


def execute_multi_step_agent(
    question: str,
    df: pd.DataFrame,
    run_id: str | None = None,
    output_root: str | Path = "output/runs",
    source_ids: list[str] | None = None,
) -> dict[str, Any]:
    question = question.strip()
    if len(question) < 2:
        raise ValueError("Please enter a question.")
    if df.empty:
        raise ValueError("This question needs an analyzed run dataset. Upload/analyze a dataset first.")

    root = Path(output_root)
    memory = AgentMemory(root)
    prior_context = memory.context(5)
    plan = build_multi_step_plan(question, df)
    clauses = plan["subquestions"]
    trace: list[dict[str, Any]] = []

    trace.append({"step": 1, "action": "preflight_dataset", "status": "completed", "detail": f"Dataset available: {len(df)} rows × {len(df.columns)} columns."})
    trace.append({"step": 2, "action": "decompose_question", "status": "completed", "detail": f"Detected {len(clauses)} analytical sub-question(s)."})
    trace.append({"step": 3, "action": "build_dependency_plan", "status": "completed", "detail": "Sub-questions will execute independently before final evidence synthesis."})

    results: list[dict[str, Any]] = []
    step_failures: list[dict[str, Any]] = []
    for idx, clause in enumerate(clauses, 1):
        intent = _classify(clause)
        trace.append({"step": idx + 3, "action": f"execute_step_{idx}", "status": "running", "detail": f"Executing '{clause}' via intent={intent}."})
        try:
            result = answer_agent_question(
                df=df,
                question=clause,
                run_id=run_id,
                output_root=root,
                source_ids=source_ids,
                persist_memory=False,
            )
            grounded = bool(result.get("grounded"))
            evidence = result.get("evidence")
            if not grounded or not evidence:
                raise ValueError("Sub-question returned no grounded evidence.")
            results.append({"question": clause, "intent": intent, "answer": result.get("answer", ""), "evidence": evidence, "chart": result.get("chart"), "confidence": result.get("confidence")})
            trace[-1]["status"] = "completed"
            trace[-1]["detail"] = f"Grounded result returned for intent={result.get('intent', intent)}."
        except Exception as exc:
            trace[-1]["status"] = "failed"
            trace[-1]["detail"] = str(exc)
            step_failures.append({"question": clause, "error": str(exc)})
            break

    if step_failures:
        trace.append({"step": len(trace) + 1, "action": "validate_steps", "status": "failed", "detail": "At least one sub-question failed; final synthesis was blocked."})
        raise ValueError(f"Multi-step execution stopped safely: {step_failures[0]['error']}")

    trace.append({"step": len(trace) + 1, "action": "synthesize_evidence", "status": "completed", "detail": f"Combined {len(results)} grounded analytical result(s)."})
    answers = [r["answer"] for r in results if r.get("answer")]
    combined = " ".join(answers)
    trace.append({"step": len(trace) + 1, "action": "validate_final_answer", "status": "completed", "detail": "Every executed sub-question has grounded evidence; synthesis is evidence-backed."})
    trace.append({"step": len(trace) + 1, "action": "finalize_answer", "status": "completed", "detail": "Multi-step answer passed execution and evidence validation."})

    combined_evidence = {
        "subquestions": [
            {"question": r["question"], "intent": r["intent"], "evidence": r["evidence"]}
            for r in results
        ]
    }
    charts = [r.get("chart") for r in results if r.get("chart")]
    result = {
        "intent": "multi_step",
        "question": question,
        "answer": combined,
        "grounded": True,
        "note": "Each sub-answer was computed independently from observed data and then synthesized; observed contribution does not prove causation.",
        "evidence": combined_evidence,
        "agent_execution": {
            "status": "completed",
            "plan_intent": "multi_step",
            "trace": trace,
            "execution_attempts": [1],
            "recovery_used": False,
            "validation": {"grounded": True, "evidence_present": True, "steps_completed": len(results)},
        },
        "agent": {
            "intent": "multi_step",
            "routing": "decompose-select-execute-synthesize-validate",
            "confidence": 0.94,
            "plan": plan,
            "memory_turns": len(prior_context),
            "memory_used": bool(prior_context),
            "subquestion_count": len(results),
        },
    }
    if charts:
        result["charts"] = charts
        result["chart"] = charts[0]
    # Overall confidence is conservative: it cannot exceed the weakest sub-answer.
    sub_conf = []
    for r in results:
        c = r.get("confidence")
        if isinstance(c, dict) and isinstance(c.get("score"), (int, float)):
            sub_conf.append(c)
    if sub_conf:
        # Start with explainable confidence over the synthesized evidence, then bound it by the weakest sub-answer.
        explainable = assess_confidence(result, df, question)
        weakest = min(sub_conf, key=lambda c: float(c.get("score", 0)))
        bounded = min(float(explainable.get("score", 0)), float(weakest.get("score", 0)))
        explainable["score"] = round(bounded, 2)
        explainable["level"] = "high" if bounded >= 0.85 else "medium" if bounded >= 0.65 else "low"
        explainable["label"] = f"{explainable['level'].title()} confidence"
        explainable["basis"] = ["multi-step confidence is bounded by the weakest validated sub-answer"] + list(explainable.get("basis", []))
        explainable["uncertainty"] = sorted({u for c in sub_conf for u in c.get("uncertainty", [])} | set(explainable.get("uncertainty", [])))
        explainable["aggregation"] = {"policy": "bounded_by_weakest_subanswer", "weakest_subanswer_score": round(float(weakest.get("score", 0)), 2)}
        result["confidence"] = calibrate_confidence(explainable, result, df)
    else:
        result["confidence"] = calibrate_confidence(assess_confidence(result, df, question), result, df)
    memory.append(question, result)
    return result
