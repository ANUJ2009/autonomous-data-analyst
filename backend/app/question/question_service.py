from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px

from app.planner.analysis_planner import (
    detect_date_columns,
    get_categorical_columns,
    get_numeric_columns,
    infer_measure_roles,
)
from app.statistics.statistical_engine import analyze_correlation
from app.question.memory import ConversationMemory
from app.question.dataset_intelligence import (
    answer_dataset_question,
)
from app.investigation.root_cause import investigate_change
from app.visualization.chart_export import write_animated_chart


METRIC_SYNONYMS = {
    "revenue": ["revenue", "sales", "turnover"],
    "cost": ["cost", "expense"],
    "profit": ["profit", "income", "earnings"],
    "discount": ["discount"],
    "quantity": ["quantity", "qty", "units"],
}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9_ ]+", " ", text.lower()).strip()


def _metric_column(df: pd.DataFrame, question: str) -> str | None:
    """Resolve only the metric the user actually requested.

    Never silently substitute revenue (or the first numeric column) for a
    missing profit/cost metric. That behaviour creates plausible but false
    answers and was the source of the Ask Analyst metric mismatch.
    """
    q = _norm(question).replace("_", " ")
    roles = infer_measure_roles(df)

    # Prefer explicit semantic intent. Match whole words so e.g. "profit"
    # cannot accidentally match a similarly named unrelated column.
    requested_role = None
    role_words = {
        "revenue": ("revenue", "sales", "turnover"),
        "cost": ("cost", "costs", "expense", "expenses"),
        "profit": ("profit", "profits", "income", "earnings"),
        "discount": ("discount", "discounts"),
        "quantity": ("quantity", "qty", "units", "unit"),
    }
    for role, words in role_words.items():
        if any(re.search(rf"\b{re.escape(word)}\b", q) for word in words):
            requested_role = role
            break

    if requested_role:
        candidates = roles.get(requested_role) or []
        if candidates:
            return candidates[0]
        # Exact column-name match is allowed for custom metric names.
        for col in get_numeric_columns(df):
            name = _norm(str(col)).replace("_", " ")
            if name and re.search(rf"\b{re.escape(name)}\b", q):
                return col
        raise ValueError(
            f"The dataset has no identifiable {requested_role} column. "
            "I won't substitute a different metric. Check the dataset schema or ask about a metric that exists."
        )

    for col in get_numeric_columns(df):
        name = _norm(str(col)).replace("_", " ")
        if name and re.search(rf"\b{re.escape(name)}\b", q):
            return col

    numeric = get_numeric_columns(df)
    # Generic totals may use the primary numeric measure only when the user
    # did not name a semantic metric such as profit or revenue.
    return (roles.get("revenue") or numeric or [None])[0]


def _dimension_column(df: pd.DataFrame, question: str) -> str | None:
    q = _norm(question)
    categorical = get_categorical_columns(df)
    for col in categorical:
        name = _norm(str(col)).replace("_", " ")
        if name and (name in q or name.rstrip("s") in q):
            return col
    # Common business dimensions.
    for hint in ("product", "category", "region", "customer", "segment", "channel"):
        for col in categorical:
            if hint in _norm(str(col)):
                return col
    return None


def _value_mentioned(df: pd.DataFrame, dimension: str, question: str) -> list[str]:
    q = _norm(question)
    matches = []
    for value in df[dimension].dropna().astype(str).unique():
        v = _norm(value)
        if len(v) >= 2 and v in q:
            matches.append(value)
    return matches


def _write_chart(frame: pd.DataFrame, spec: dict[str, Any], output_dir: Path, run_id: str) -> str:
    output_dir.mkdir(parents=True, exist_ok=True)
    kind = spec["kind"]
    if kind == "bar":
        fig = px.bar(frame, x=spec["x"], y=spec["y"], title=spec["title"], text_auto=".2s")
    elif kind == "line":
        fig = px.line(frame, x=spec["x"], y=spec["y"], title=spec["title"], markers=True)
    else:
        fig = px.scatter(frame, x=spec["x"], y=spec["y"], title=spec["title"])
    path = output_dir / f"question_{len(list(output_dir.glob('question_*.html'))) + 1}.html"
    write_animated_chart(fig, path)
    return f"/outputs/runs/{run_id}/questions/{path.name}"


def _answer_ranking(df: pd.DataFrame, question: str, run_id: str, output_root: Path, ascending: bool) -> dict:
    dimension = _dimension_column(df, question)
    metric = _metric_column(df, question)
    if not dimension or not metric:
        raise ValueError("I could not identify a category and metric for this question.")
    work = df[[dimension, metric]].copy()
    work[metric] = pd.to_numeric(work[metric], errors="coerce")
    work = work.dropna()
    grouped = work.groupby(dimension, dropna=False)[metric].sum().reset_index()
    grouped = grouped.sort_values(metric, ascending=ascending)
    if grouped.empty:
        raise ValueError("There is not enough valid data to answer this question.")
    leader = grouped.iloc[0]
    total_positive = grouped.loc[grouped[metric] > 0, metric].sum()
    share = float(leader[metric] / total_positive * 100) if total_positive else None
    direction = "lowest" if ascending else "highest"
    top = grouped.head(10).copy()
    chart_url = _write_chart(
        top.sort_values(metric, ascending=not ascending),
        {"kind": "bar", "x": dimension, "y": metric, "title": f"{direction.title()} {metric} by {dimension}"},
        output_root / "questions",
        run_id,
    )
    answer = f"{leader[dimension]} has the {direction} {metric}, totaling {leader[metric]:,.2f}."
    if share is not None:
        answer += f" That is approximately {share:.1f}% of the positive {metric} total across {dimension} groups."
    return {
        "intent": "ranking",
        "answer": answer,
        "evidence": {"dimension": dimension, "metric": metric, "leader": str(leader[dimension]), "value": float(leader[metric]), "share_percent": share},
        "chart": {"url": chart_url, "title": f"{metric} by {dimension}", "type": "bar"},
    }


def _answer_grouped_total(df: pd.DataFrame, question: str, run_id: str, output_root: Path) -> dict[str, Any]:
    dimension = _dimension_column(df, question)
    metric = _metric_column(df, question)
    if not dimension:
        raise ValueError(
            "I can't calculate this by product because the dataset has no product/category dimension column. "
            "This dataset may store products as separate columns; product-level profit needs a profit value for each product."
        )
    work = df[[dimension, metric]].copy()
    work[metric] = pd.to_numeric(work[metric], errors="coerce")
    work = work.dropna(subset=[dimension, metric])
    grouped = work.groupby(dimension, dropna=False)[metric].sum().reset_index()
    if grouped.empty:
        raise ValueError("There are no valid category/metric values to group.")
    grouped = grouped.sort_values(metric, ascending=False)
    chart_url = _write_chart(
        grouped.head(20),
        {"kind": "bar", "x": dimension, "y": metric, "title": f"{metric} by {dimension}"},
        output_root / "questions", run_id,
    )
    rows = [{"group": str(row[dimension]), "value": float(row[metric])} for _, row in grouped.iterrows()]
    details = "; ".join(f"{row['group']}: {row['value']:,.2f}" for row in rows[:20])
    return {
        "intent": "grouped_aggregate",
        "answer": f"Total {metric} by {dimension}: {details}.",
        "evidence": {"dimension": dimension, "metric": metric, "aggregation": "sum", "groups": rows},
        "chart": {"url": chart_url, "title": f"{metric} by {dimension}", "type": "bar"},
    }


def _answer_total(df: pd.DataFrame, question: str) -> dict:
    metric = _metric_column(df, question)
    if not metric:
        raise ValueError("I could not identify a numeric metric in the question.")
    values = pd.to_numeric(df[metric], errors="coerce").dropna()
    if values.empty:
        raise ValueError(f"No valid numeric values were found for {metric}.")
    q = _norm(question)
    if "average" in q or "mean" in q:
        value = float(values.mean())
        label = "average"
    else:
        value = float(values.sum())
        label = "total"
    return {"intent": "aggregate", "answer": f"The {label} {metric} is {value:,.2f}.", "evidence": {"metric": metric, "aggregation": label, "value": value}}


def _answer_compare(df: pd.DataFrame, question: str, run_id: str, output_root: Path) -> dict:
    dimension = _dimension_column(df, question)
    metric = _metric_column(df, question)
    if not dimension or not metric:
        raise ValueError("I need a category and numeric metric to compare.")
    values = _value_mentioned(df, dimension, question)
    if len(values) < 2:
        raise ValueError(f"Please mention at least two {dimension} values to compare.")
    work = df[[dimension, metric]].copy()
    work[metric] = pd.to_numeric(work[metric], errors="coerce")
    grouped = work[work[dimension].astype(str).isin(values)].groupby(dimension)[metric].sum().reindex(values).dropna().reset_index()
    if len(grouped) < 2:
        raise ValueError("There is not enough valid data for that comparison.")
    best = grouped.iloc[grouped[metric].argmax()]
    chart_url = _write_chart(grouped, {"kind": "bar", "x": dimension, "y": metric, "title": f"{metric}: comparison"}, output_root / "questions", run_id)
    details = ", ".join(f"{row[dimension]}={row[metric]:,.2f}" for _, row in grouped.iterrows())
    return {"intent": "comparison", "answer": f"{best[dimension]} is higher for {metric} among the requested groups. Values: {details}.", "evidence": {"dimension": dimension, "metric": metric, "groups": grouped.to_dict("records")}, "chart": {"url": chart_url, "title": f"{metric} comparison", "type": "bar"}}


def _answer_trend(df: pd.DataFrame, question: str, run_id: str, output_root: Path) -> dict:
    dates = detect_date_columns(df)
    metric = _metric_column(df, question)
    if not dates or not metric:
        raise ValueError("I need a date column and numeric metric to analyze a trend.")
    date_col = dates[0]
    work = df[[date_col, metric]].copy()
    work[date_col] = pd.to_datetime(work[date_col], errors="coerce", format="mixed")
    work[metric] = pd.to_numeric(work[metric], errors="coerce")
    work = work.dropna().sort_values(date_col)
    if work.empty:
        raise ValueError("No valid date/metric pairs were found.")
    monthly = work.set_index(date_col)[metric].resample("ME").sum().reset_index()
    if len(monthly) >= 2 and monthly.iloc[0][metric] != 0:
        growth = float((monthly.iloc[-1][metric] - monthly.iloc[0][metric]) / abs(monthly.iloc[0][metric]) * 100)
        direction = "increased" if growth > 0 else "decreased" if growth < 0 else "remained stable"
        answer = f"{metric} {direction} by {abs(growth):.2f}% from the first to the latest available month."
    else:
        answer = f"The dataset contains {len(monthly)} available monthly {metric} periods."
    chart_url = _write_chart(monthly, {"kind": "line", "x": date_col, "y": metric, "title": f"{metric} over time"}, output_root / "questions", run_id)
    return {"intent": "trend", "answer": answer, "evidence": {"date_column": date_col, "metric": metric, "periods": len(monthly)}, "chart": {"url": chart_url, "title": f"{metric} over time", "type": "line"}}


def _answer_relationship(df: pd.DataFrame, question: str) -> dict:
    numeric = get_numeric_columns(df)
    q = _norm(question)
    mentioned = [c for c in numeric if _norm(str(c)).replace("_", " ") in q]
    if len(mentioned) < 2:
        roles = infer_measure_roles(df)
        mentioned = [x for role in ("cost", "revenue", "discount", "profit") for x in roles.get(role, []) if x in numeric][:2]
    if len(mentioned) < 2:
        raise ValueError("I need two numeric metrics to analyze a relationship.")
    x, y = mentioned[:2]
    result = analyze_correlation(df, x, y)
    r = result.get("coefficient")
    p = result.get("p_value")
    if r is None:
        raise ValueError("A correlation could not be calculated for those metrics.")
    strength = "strong" if abs(r) >= 0.6 else "moderate" if abs(r) >= 0.3 else "weak"
    direction = "positive" if r > 0 else "negative" if r < 0 else "zero"
    answer = f"{x} and {y} have a {strength} {direction} association (r={r:.3f}, p={p:.4f}). This is association in the observed sample, not proof of causation."
    return {"intent": "relationship", "answer": answer, "evidence": result}


def answer_question(df: pd.DataFrame, question: str, run_id: str, output_root: str | Path) -> dict:
    question = question.strip()
    if not question:
        raise ValueError("Please enter a question.")

    dataset_result = answer_dataset_question(df, question)
    if dataset_result is not None:
        return dataset_result

    root = Path(output_root)
    q = _norm(question)
    if any(word in q for word in ("highest", "top", "best", "maximum", "max")):
        if not _dimension_column(df, question):
            raise ValueError("I can't rank groups because the dataset has no matching categorical dimension. Check that a product/category column exists.")
        result = _answer_ranking(df, question, run_id, root, ascending=False)
    elif any(word in q for word in ("lowest", "bottom", "worst", "minimum", "min")):
        if not _dimension_column(df, question):
            raise ValueError("I can't rank groups because the dataset has no matching categorical dimension. Check that a product/category column exists.")
        result = _answer_ranking(df, question, run_id, root, ascending=True)
    elif any(word in q for word in ("compare", "versus", " vs ")):
        result = _answer_compare(df, question, run_id, root)
    elif any(word in q for word in ("trend", "over time", "monthly", "month by month")):
        result = _answer_trend(df, question, run_id, root)
    elif any(word in q for word in ("relationship", "associated", "correlation", "correlate")):
        result = _answer_relationship(df, question)
    elif (
        any(phrase in q for phrase in ("for each", "by each", "per product", "per category", "by product", "by category", "for every"))
        or re.search(r"\b(each|every)\b", q)
    ) and any(word in q for word in ("total", "sum", "profit", "revenue", "sales", "cost", "quantity", "units", "average", "mean")):
        result = _answer_grouped_total(df, question, run_id, root)
    elif any(word in q for word in ("total", "how much", "sum", "average", "mean")):
        result = _answer_total(df, question)
    else:
        raise ValueError("I couldn't map that question to a supported analysis yet. Try asking for a highest/lowest value, total/average, trend, comparison, or relationship.")

    result["question"] = question
    result["grounded"] = True
    result["note"] = "Answer is computed from the active analysis dataset; statistical association does not imply causation."
    return result


# ---- Step 12: multi-step question orchestration ---------------------------

def _recommend_from_result(result: dict[str, Any]) -> str | None:
    intent = result.get("intent")
    ev = result.get("evidence", {})
    if intent == "ranking":
        leader = ev.get("leader")
        dimension = ev.get("dimension")
        metric = ev.get("metric")
        if leader and dimension and metric:
            return f"Investigate what differentiates the leading {dimension} ({leader}) and whether its {metric} performance can be replicated in weaker segments."
    if intent == "trend":
        return "Validate the time trend with segment-level analysis before making a business decision from the overall movement."
    if intent == "relationship":
        return "Treat the relationship as association, then test segment and time-based factors before interpreting it as a business driver."
    if intent == "comparison":
        return "Investigate the drivers behind the gap between the compared groups and validate whether the difference persists over time."
    return None


def _split_compound_question(question: str) -> list[str]:
    """Split common compound questions while preserving the second clause."""
    q = question.strip().rstrip("?")
    pattern = r"\s+(?=(?:and what do you recommend|and what should we do|and what should we|and then|then what should we do)\b)"
    parts = re.split(pattern, q, maxsplit=1, flags=re.I)
    if len(parts) == 1:
        parts = re.split(r"\s+and\s+(?=(?:which|what|how|show|compare|why)\b)", q, maxsplit=1, flags=re.I)
    cleaned = []
    for part in parts:
        part = re.sub(r"^and\s+", "", part.strip(), flags=re.I)
        if part:
            cleaned.append(part)
    return cleaned


def _answer_filtered_ranking(df: pd.DataFrame, question: str, run_id: str, output_root: Path, ascending: bool) -> dict[str, Any] | None:
    dimension = _dimension_column(df, question)
    if not dimension:
        return None
    values = _value_mentioned(df, dimension, question)
    if not values:
        return None
    # If a question names one value, treat it as a filter and rank by another dimension.
    filtered = df[df[dimension].astype(str).isin(values)].copy()
    if filtered.empty:
        return None
    # Look for a second dimension after removing the filter value from the question.
    other_dims = [c for c in get_categorical_columns(df) if c != dimension]
    q2 = _norm(question)
    target = None
    for col in other_dims:
        n = _norm(str(col)).replace("_", " ")
        if n in q2 or n.rstrip("s") in q2:
            target = col
            break
    if not target:
        return None
    metric = _metric_column(df, question)
    work = filtered[[target, metric]].copy()
    work[metric] = pd.to_numeric(work[metric], errors="coerce")
    grouped = work.groupby(target)[metric].sum().reset_index().sort_values(metric, ascending=ascending)
    if grouped.empty:
        return None
    leader = grouped.iloc[0]
    direction = "lowest" if ascending else "highest"
    answer = f"Within {dimension}={values[0]}, {leader[target]} has the {direction} {metric}, totaling {leader[metric]:,.2f}."
    chart_url = _write_chart(grouped.head(10), {"kind":"bar","x":target,"y":metric,"title":f"{metric} by {target} for {values[0]}"}, output_root / "questions", run_id)
    return {"intent":"filtered_ranking","answer":answer,"evidence":{"filter_dimension":dimension,"filter_values":values,"dimension":target,"metric":metric,"leader":str(leader[target]),"value":float(leader[metric])},"chart":{"url":chart_url,"title":f"{metric} by {target}","type":"bar"}}



def _answer_followup(df: pd.DataFrame, question: str, prior: dict[str, Any], run_id: str, output_root: str | Path) -> dict[str, Any] | None:
    """Resolve common conversational references from the previous analytical result."""
    q = _norm(question)
    prev = prior.get("result", prior)
    evidence = prev.get("evidence", {}) if isinstance(prev, dict) else {}
    intent = prev.get("intent") if isinstance(prev, dict) else None
    if not prev:
        return None

    # "what about the second best?" / "who is second?"
    if intent == "ranking" and ("second" in q or "runner up" in q or "runner-up" in q):
        dimension = evidence.get("dimension")
        metric = evidence.get("metric")
        if dimension and metric:
            work = df[[dimension, metric]].copy()
            work[metric] = pd.to_numeric(work[metric], errors="coerce")
            grouped = work.groupby(dimension, dropna=False)[metric].sum().reset_index().sort_values(metric, ascending=False)
            if len(grouped) >= 2:
                row = grouped.iloc[1]
                return {"intent":"follow_up", "answer":f"The second-best {dimension} for {metric} is {row[dimension]}, totaling {row[metric]:,.2f}.", "evidence":{"dimension":dimension,"metric":metric,"rank":2,"segment":str(row[dimension]),"value":float(row[metric])}, "grounded":True, "note":"This follow-up is resolved from the same active analysis dataset and previous ranking context."}

    # "compare it with the second best" / "compare laptop with phone"
    if intent == "ranking" and "compare" in q and ("second" in q or "runner" in q):
        dimension = evidence.get("dimension")
        metric = evidence.get("metric")
        leader = evidence.get("leader")
        if dimension and metric and leader:
            work = df[[dimension, metric]].copy()
            work[metric] = pd.to_numeric(work[metric], errors="coerce")
            grouped = work.groupby(dimension, dropna=False)[metric].sum().reset_index().sort_values(metric, ascending=False)
            if len(grouped) >= 2:
                chosen = grouped.iloc[:2]
                first, second = chosen.iloc[0], chosen.iloc[1]
                gap = float(first[metric] - second[metric])
                pct = gap / abs(float(second[metric])) * 100 if second[metric] else None
                detail = f"{first[dimension]}={first[metric]:,.2f} vs {second[dimension]}={second[metric]:,.2f}; gap={gap:,.2f}"
                if pct is not None:
                    detail += f" ({pct:.1f}% above the second-best group)."
                else:
                    detail += "."
                return {"intent":"follow_up_comparison", "answer":f"Compared with the second-best {dimension}, {detail}", "evidence":{"dimension":dimension,"metric":metric,"groups":chosen.to_dict("records"),"gap":gap,"gap_percent_vs_second":pct}, "grounded":True, "note":"Comparison uses the same dataset and previous ranking context."}

    # "why?" after a ranking: give measurable, non-causal explanation.
    if intent == "ranking" and re.fullmatch(r"(?:why|why is that|why so|how so)", q):
        dimension = evidence.get("dimension")
        metric = evidence.get("metric")
        leader = evidence.get("leader")
        if dimension and metric and leader:
            work = df[[dimension, metric]].copy()
            work[metric] = pd.to_numeric(work[metric], errors="coerce")
            grouped = work.groupby(dimension, dropna=False)[metric].sum().reset_index().sort_values(metric, ascending=False)
            if not grouped.empty:
                top = grouped.iloc[0]
                second = grouped.iloc[1] if len(grouped) > 1 else None
                total = grouped.loc[grouped[metric] > 0, metric].sum()
                share = float(top[metric] / total * 100) if total else None
                if second is not None:
                    gap = float(top[metric] - second[metric])
                    answer = f"{leader} ranks first because its observed {metric} total is {top[metric]:,.2f}, ahead of {second[dimension]} at {second[metric]:,.2f} by {gap:,.2f}."
                else:
                    answer = f"{leader} ranks first because its observed {metric} total is {top[metric]:,.2f}."
                if share is not None:
                    answer += f" It represents about {share:.1f}% of the positive {metric} total across {dimension} groups."
                return {"intent":"follow_up_explanation", "answer":answer, "evidence":{"dimension":dimension,"metric":metric,"leader":leader,"share_percent":share}, "grounded":True, "note":"This explains the observed ranking using measured values; it does not establish causation."}
    return None


def answer_complex_question(df: pd.DataFrame, question: str, run_id: str, output_root: str | Path) -> dict[str, Any]:
    """Answer a compound question using multiple deterministic analytical steps."""
    memory = ConversationMemory(Path(output_root))
    prior = memory.last()
    q_norm = _norm(question)
    # Step 18: investigate observed metric changes before generic question routing.
    change_words = ("why did", "why has", "why is", "what caused", "reason for", "driver", "drivers")
    change_signal = any(x in q_norm for x in change_words) and any(x in q_norm for x in ("increase", "increased", "decrease", "decreased", "drop", "decline", "change", "changed", "rise", "grew", "growth"))
    if change_signal:
        try:
            investigation = investigate_change(df, question)
            investigation["question"] = question
            investigation["plan"] = [{"step": 1, "question": question, "intent": "root_cause_investigation", "status": "completed", "method": "time_and_segment_contribution"}]
            memory.append(question, investigation)
            return investigation
        except ValueError:
            pass
    followup = _answer_followup(df, question, prior, run_id, output_root) if prior else None
    if followup is not None:
        followup["question"] = question
        followup["plan"] = [{"step": 1, "question": question, "intent": followup.get("intent"), "status": "completed", "context_from_previous_turn": True}]
        memory.append(question, followup)
        return followup

    clauses = _split_compound_question(question)
    # A single clause uses the established engine unchanged.
    if len(clauses) <= 1:
        result = answer_question(df, question, run_id, output_root)
        result["plan"] = [{"step": 1, "question": question, "intent": result.get("intent"), "status": "completed"}]
        memory.append(question, result)
        return result

    steps: list[dict[str, Any]] = []
    recommendations: list[str] = []
    charts: list[dict[str, Any]] = []
    for idx, clause in enumerate(clauses, 1):
        try:
            result = answer_question(df, clause, run_id, output_root)
        except ValueError as exc:
            # Recommendation clause is handled deterministically from prior evidence.
            if re.search(r"recommend|should (we|i)|what should", clause, flags=re.I) and steps:
                rec = _recommend_from_result(steps[-1].get("result", {}))
                if rec:
                    steps.append({"step": idx, "question": clause, "intent": "recommendation", "status": "completed", "answer": rec})
                    recommendations.append(rec)
                    continue
            raise ValueError(f"Step {idx}: {exc}") from exc
        rec = _recommend_from_result(result)
        if rec:
            recommendations.append(rec)
        if result.get("chart"):
            charts.append(result["chart"])
        steps.append({"step": idx, "question": clause, "intent": result.get("intent"), "status": "completed", "answer": result.get("answer"), "evidence": result.get("evidence"), "result": result})

    answer_lines = [s["answer"] for s in steps if s.get("answer")]
    final = {
        "question": question,
        "intent": "multi_step",
        "answer": " ".join(answer_lines),
        "steps": [{k:v for k,v in s.items() if k != "result"} for s in steps],
        "recommendations": list(dict.fromkeys(recommendations)),
        "charts": charts,
        "grounded": True,
        "note": "Each step is computed from the active analysis dataset; statistical association does not imply causation.",
    }
    memory.append(question, final)
    return final
