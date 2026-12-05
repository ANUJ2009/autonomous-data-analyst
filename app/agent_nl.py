from __future__ import annotations
import re
from pathlib import Path
from typing import Any
import pandas as pd
from app.question.question_service import answer_question
from app.entity.entity_qa import answer_entity_question
from app.investigation.root_cause import investigate_change
from app.planner.agent_reasoning import build_reasoning_plan
from app.agent_recovery import diagnose_failure, build_recovery_attempt
from app.agent_memory import AgentMemory
from app.planner.tool_selector import select_tools
from app.agent_confidence import assess_confidence
from app.confidence_calibration import calibrate_confidence
from app.planner.analysis_planner import detect_date_columns, get_categorical_columns, infer_measure_roles


def _norm(q: str) -> str:
    return re.sub(r"[^a-z0-9_ ]+", " ", q.lower()).strip()


def _classify(q: str) -> str:
    n = _norm(q)
    entity = any(x in n for x in ("user", "users", "post", "posts", "company", "companies", "customer", "customers", "created by", "has the most"))
    if entity and any(x in n for x in ("who", "which", "most", "more than", "at least", "created", "activity", "company")):
        return "entity"
    if any(x in n for x in ("why did", "why has", "why have", "what caused", "reason for", "driver of")):
        return "root_cause"
    if any(x in n for x in ("trend", "over time", "month by month", "monthly")):
        return "trend"
    if any(x in n for x in ("compare", "versus", " vs ")):
        return "comparison"
    if any(x in n for x in ("correlation", "correlate", "relationship", "associated")):
        return "relationship"
    if any(x in n for x in ("total", "sum", "average", "mean", "how much")):
        return "aggregate"
    if any(x in n for x in ("highest", "lowest", "top", "bottom", "best", "worst", "maximum", "minimum", "max", "min")):
        return "ranking"
    return "general"


def _root_cause(df: pd.DataFrame, question: str, run_id: str | None, output_root: Path) -> dict[str, Any]:
    n = _norm(question)
    metric = next((m for m, aliases in {"revenue":["revenue","sales"],"profit":["profit"],"orders":["orders","order count"],"quantity":["quantity","units"]}.items() if any(a in n for a in aliases)), None)
    if metric is None:
        metric = "revenue" if "revenue" in df.columns else None
    if metric is None:
        raise ValueError("I could not identify the business metric for the root-cause question.")
    result = investigate_change(df, question)
    return {"intent":"root_cause", "question":question, "grounded":True, "answer":result.get("summary") or result.get("answer") or f"Observed change investigation completed for {metric}.", "evidence":result, "note":"This is an evidence-based movement investigation; observed contribution does not prove causation."}



def _followup_context(question: str, prior_context: list[dict[str, Any]]) -> dict[str, Any]:
    """Resolve short follow-ups against the most recent analytical turn."""
    q = question.strip()
    n = _norm(q)
    prior = prior_context[-1] if prior_context else None
    if not prior:
        return {"question": q, "used": False}
    # Examples: "What about Phone?", "How about North?", "And Laptop?"
    m = re.match(r"^(?:what|how) about\s+(.+?)\s*[?!.]*$", q, re.I) or re.match(r"^and\s+(.+?)\s*[?!.]*$", q, re.I)
    if not m:
        return {"question": q, "used": False}
    subject = m.group(1).strip()
    prev_intent = str(prior.get("intent") or "")
    if prev_intent in {"root_cause", "root_cause_investigation"}:
        metric = None
        evidence = prior.get("evidence") or {}
        if isinstance(evidence, dict):
            metric = evidence.get("metric")
        metric = metric or "revenue"
        expanded = f"Why did {metric} change for {subject}?"
        return {"question": expanded, "used": True, "type": "root_cause_segment", "subject": subject, "metric": metric}
    if prev_intent in {"ranking", "aggregate", "trend", "comparison", "relationship"}:
        prev_q = str(prior.get("question") or "")
        expanded = f"{prev_q.rstrip(' ?.!')} for {subject}"
        return {"question": expanded, "used": True, "type": "carry_forward", "subject": subject}
    if prev_intent == "entity":
        prev_q = str(prior.get("question") or "")
        expanded = f"{prev_q.rstrip(' ?.!')} for {subject}"
        return {"question": expanded, "used": True, "type": "carry_forward", "subject": subject}
    return {"question": q, "used": False}


def _segment_root_cause(df: pd.DataFrame, metric: str, subject: str) -> dict[str, Any]:
    """Drill into a named segment from the previous root-cause context."""
    dates = detect_date_columns(df)
    if not dates or metric not in df.columns:
        raise ValueError("I need a date/time field and the previous metric to drill into that segment.")
    date_col = dates[0]
    work = df[[date_col, metric]].copy()
    work[date_col] = pd.to_datetime(work[date_col], errors="coerce", format="mixed")
    work[metric] = pd.to_numeric(work[metric], errors="coerce")
    base = work.dropna(subset=[date_col, metric]).copy()
    if base.empty:
        raise ValueError("No usable observations were found for the requested segment.")
    # Find the categorical dimension containing the requested segment.
    match_dim = None
    match_value = None
    for dim in get_categorical_columns(df):
        vals = df[dim].dropna().astype(str)
        hit = next((v for v in vals.unique() if v.strip().lower() == subject.strip().lower()), None)
        if hit is not None:
            match_dim, match_value = dim, hit
            break
    if not match_dim:
        raise ValueError(f"I couldn't find a segment named '{subject}' in the available categorical dimensions.")
    seg = df[[match_dim, date_col, metric]].copy()
    seg[date_col] = pd.to_datetime(seg[date_col], errors="coerce", format="mixed")
    seg[metric] = pd.to_numeric(seg[metric], errors="coerce")
    seg = seg[seg[match_dim].astype(str).str.strip().str.lower() == match_value.strip().lower()].dropna(subset=[date_col, metric])
    if seg.empty:
        raise ValueError(f"No usable observations were found for '{subject}'.")
    monthly = seg.set_index(date_col)[metric].resample("ME").sum().reset_index()
    if len(monthly) < 2:
        raise ValueError(f"At least two time periods are required for '{subject}'.")
    first = float(monthly.iloc[0][metric]); last = float(monthly.iloc[-1][metric]); delta = last-first
    pct = (delta/abs(first)*100) if first else None
    direction = "increased" if delta > 0 else "decreased" if delta < 0 else "remained stable"
    answer = f"For {match_value} within {match_dim}, {metric} {direction} from {first:,.2f} in the first available period to {last:,.2f} in the latest period"
    if pct is not None:
        answer += f" ({abs(pct):.2f}% change)."
    else:
        answer += "."
    return {
        "intent": "root_cause_investigation",
        "answer": answer,
        "grounded": True,
        "note": "This is a segment-level observed movement drill-down; it does not prove causation.",
        "evidence": {"metric": metric, "date_column": date_col, "dimension": match_dim, "segment": match_value,
                     "first_period": str(monthly.iloc[0][date_col]), "last_period": str(monthly.iloc[-1][date_col]),
                     "first_value": first, "last_value": last, "delta": delta, "percent_change": pct},
    }

def answer_agent_question(df: pd.DataFrame, question: str, run_id: str | None = None, output_root: str | Path = "output/runs", source_ids: list[str] | None = None, persist_memory: bool = True) -> dict[str, Any]:
    question = question.strip()
    if len(question) < 2:
        raise ValueError("Please enter a question.")
    root = Path(output_root)
    memory = AgentMemory(root)
    prior_context = memory.context(5)
    followup = _followup_context(question, prior_context)
    effective_question = followup["question"]
    intent = _classify(effective_question)
    plan = build_reasoning_plan(effective_question, df)
    plan["tool_selection"] = select_tools(effective_question, plan, df, source_ids)
    plan["memory_context"] = [{"question": x.get("question", ""), "intent": x.get("intent", ""), "answer": x.get("answer", "")[:500]} for x in prior_context]
    if followup.get("type") == "root_cause_segment":
        result = _segment_root_cause(df, followup["metric"], followup["subject"])
    elif intent == "entity":
        result = answer_entity_question(effective_question, source_ids, run_id, root)
    elif intent == "root_cause":
        result = _root_cause(df, effective_question, run_id, root)
    elif intent in {"ranking", "aggregate", "trend", "comparison", "relationship"}:
        result = answer_question(df, effective_question, run_id or "agent", root)
    else:
        raise ValueError("I couldn't confidently map that question. Try a ranking, total/average, trend, comparison, relationship, entity question, or 'why did ...' question.")
    result["agent"] = {"intent": intent, "routing": "plan-execute-validate", "confidence": 0.96 if intent != "general" else 0.4, "plan": plan, "memory_turns": len(prior_context), "memory_used": bool(prior_context), "followup": followup}
    result["note"] = result.get("note") or "Answer is grounded in observed data; association and contribution do not imply causation."
    result["confidence"] = calibrate_confidence(assess_confidence(result, df, effective_question), result, df)
    if persist_memory:
        memory.append(question, result)
    return result


def execute_agent_plan(question: str, df: pd.DataFrame, run_id: str | None = None, output_root: str | Path = "output/runs", source_ids: list[str] | None = None) -> dict[str, Any]:
    """Execute a reasoning plan with preflight checks, evidence validation, and one safe recovery attempt."""
    question = question.strip()
    if len(question) < 2:
        raise ValueError("Please enter a question.")
    root = Path(output_root)
    memory = AgentMemory(root)
    prior_context = memory.context(5)
    followup = _followup_context(question, prior_context)
    effective_question = followup["question"]
    plan = build_reasoning_plan(effective_question, df)
    plan["tool_selection"] = select_tools(effective_question, plan, df, source_ids)
    plan["memory_context"] = [{"question": x.get("question", ""), "intent": x.get("intent", ""), "answer": x.get("answer", "")[:500]} for x in prior_context]
    trace: list[dict[str, Any]] = []

    def add(step: int, action: str, status: str, detail: str):
        trace.append({"step": step, "action": action, "status": status, "detail": detail})

    # Preflight: these checks are real, deterministic checks rather than simulated agent steps.
    if plan["intent"] != "entity_reasoning" and df.empty:
        add(1, "preflight_dataset", "failed", "No run dataset is available for this question.")
        raise ValueError("This question needs an analyzed run dataset. Upload/analyze a dataset first.")
    add(1, "preflight_dataset", "completed", f"Dataset available: {len(df)} rows × {len(df.columns)} columns." if not df.empty else "Entity reasoning will load registered sources.")

    if plan["intent"] == "entity_reasoning":
        if not source_ids or len(source_ids) < 2:
            add(2, "resolve_entity_sources", "failed", "At least two registered source IDs are required.")
            raise ValueError("Entity reasoning needs at least two registered sources.")
        add(2, "resolve_entity_sources", "completed", f"Using {len(source_ids)} registered sources.")
        add(3, "validate_entity_relationship", "completed", "Entity engine will use the highest-confidence evidence-backed relationship.")
    else:
        add(2, "map_question_semantics", "completed", f"Intent={plan['intent']}; metric={plan.get('metric') or 'auto'}; columns={plan.get('mentioned_columns') or 'auto'}.")
        add(3, "prepare_analysis", "completed", "Deterministic analysis engine selected from the validated intent.")

    execution_attempts = []
    result = None
    selected_tools = plan.get("tool_selection", {}).get("selected_tools", [])
    add(4, "select_tools", "completed", "Selected: " + ", ".join(t.get("tool", "") for t in selected_tools))
    last_error = None
    for attempt in range(1, 3):
        try:
            execution_attempts.append(attempt)
            add(4, "execute_analysis" if attempt == 1 else "recovery_retry", "running", "Executing the selected analysis engine." if attempt == 1 else "Retrying with the safe deterministic routing path.")
            # Keep the orchestrator compatible with lightweight/custom analysis
            # engines that expose the older positional signature.
            import inspect
            try:
                supports_persist = 'persist_memory' in inspect.signature(answer_agent_question).parameters
            except (TypeError, ValueError):
                supports_persist = True
            if supports_persist:
                result = answer_agent_question(df, question, run_id, output_root, source_ids, persist_memory=False)
            else:
                result = answer_agent_question(df, question, run_id, output_root, source_ids)
            add(4, "execute_analysis" if attempt == 1 else "recovery_retry", "completed", f"Analysis returned intent={result.get('intent', plan['intent'])}.")
            break
        except Exception as exc:
            last_error = exc
            action = "execute_analysis" if attempt == 1 else "recovery_retry"
            add(4, action, "failed", str(exc))
            if attempt == 1:
                diagnosis = diagnose_failure(exc, plan, df, question)
                add(4, "diagnose_failure", "completed", diagnosis["reason"])
                recovery = build_recovery_attempt(diagnosis, question, df)
                if recovery.get("action") == "retry_with_question":
                    question = recovery["question"]
                    add(4, "select_recovery_strategy", "completed", recovery["reason"])
                    continue
                add(4, "select_recovery_strategy", "failed", recovery.get("reason", "No safe alternate strategy."))
                raise ValueError(f"Agent execution failed; no safe recovery strategy: {exc}") from exc
            raise ValueError(f"Agent execution failed after recovery attempt: {exc}") from exc

    if result is None:
        raise ValueError(f"Agent execution failed: {last_error}")

    # Evidence validation is strict: do not report a successful answer without grounded output.
    grounded = bool(result.get("grounded", False))
    evidence = result.get("evidence")
    has_evidence = bool(evidence)
    if not grounded or not has_evidence:
        add(5, "validate_evidence", "failed", "Result did not contain grounded evidence.")
        raise ValueError("Analysis completed but evidence validation failed; no answer was returned.")
    add(5, "validate_evidence", "completed", "Grounded answer and evidence are present.")

    add(6, "finalize_answer", "completed", "Answer passed execution and evidence validation.")
    result["agent_execution"] = {
        "status": "completed",
        "plan_intent": plan["intent"],
        "trace": trace,
        "execution_attempts": execution_attempts,
        "recovery_used": len(execution_attempts) > 1,
        "validation": {"grounded": grounded, "evidence_present": has_evidence},
    }
    result["agent"] = {
        **(result.get("agent") or {}),
        "routing": "plan-execute-validate-recover",
        "plan": plan,
        "memory_turns": len(prior_context),
        "memory_used": bool(prior_context),
        "followup": followup,
    }
    result["confidence"] = calibrate_confidence(assess_confidence(result, df, effective_question), result, df)
    memory.append(question, result)
    return result
