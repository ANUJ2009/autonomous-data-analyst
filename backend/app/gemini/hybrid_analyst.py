
from __future__ import annotations

import re
import json
import os
from pathlib import Path
from typing import Any
from app.question.dataset_intelligence import (
    answer_dataset_question,
)

import pandas as pd
import plotly.express as px

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

from app.question.question_service import (
    answer_complex_question,
    _write_chart,
)

from app.gemini.temporal_engine import (
    execute_temporal_plan,
    SUPPORTED_OPERATIONS,
)


# ==========================================================
# GEMINI PLAN SCHEMA
# ==========================================================

PLAN_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "operation": {
            "type": "STRING",
            "enum": [
                "aggregate",
                "ranking",
                "grouped_aggregate",
                "trend",
                "quarter_decline_by_segment",
                "comparison",
                "relationship",
                "temporal_aggregate",
                "temporal_trend",
                "temporal_decline",
                "temporal_growth",
                "temporal_ranking",
                "quarterly_segment_decline",
                "unsupported",
            ],
        },
        "metric": {"type": "STRING"},
        "dimension": {"type": "STRING"},
        "date_column": {"type": "STRING"},
        "aggregation": {
            "type": "STRING",
            "enum": ["sum", "mean", "count", "min", "max"],
        },
        "time_grain": {
            "type": "STRING",
            "enum": [
                "day",
                "week",
                "month",
                "quarter",
                "year",
                "none",
            ],
        },
        "direction": {
            "type": "STRING",
            "enum": [
                "increase",
                "decrease",
                "either",
                "none",
                "highest",
                "lowest",
            ],
        },
        "include_partial": {"type": "BOOLEAN"},
        "clarification": {"type": "STRING"},
    },
    "required": [
        "operation",
        "metric",
        "dimension",
        "date_column",
        "aggregation",
        "time_grain",
        "direction",
        "include_partial",
        "clarification",
    ],
}


# ==========================================================
# GEMINI CONFIGURATION
# ==========================================================

def _gemini_enabled() -> bool:
    return (
        os.getenv(
            "GEMINI_ENABLED",
            "true"
        ).strip().lower()
        not in {"0", "false", "no", "off"}
        and bool(os.getenv("GEMINI_API_KEY"))
    )


def _schema_context(
    df: pd.DataFrame
) -> list[dict[str, str]]:

    result = []

    for col in df.columns:
        series = df[col]

        result.append({
            "name": str(col),
            "dtype": str(series.dtype),
        })

    return result


# ==========================================================
# GEMINI QUERY PLANNER
# ==========================================================

def create_gemini_plan(
    question: str,
    df: pd.DataFrame
) -> dict[str, Any] | None:

    """
    Ask Gemini to map natural language to a constrained plan.
    Dataset rows are never sent to the query planner.
    """

    if not _gemini_enabled():
        return None

    client = None

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=os.environ["GEMINI_API_KEY"]
        )

        prompt = (
            "You are the query-understanding layer of an autonomous "
            "data analyst. Return only a valid JSON plan. "
            "Use exact dataset column names. Never invent columns. "
            "Use empty strings for unused columns. "

            "For totals or averages grouped by time, "
            "choose temporal_aggregate. "

            "For time-based trends, choose temporal_trend. "

            "For largest decline across consecutive periods, "
            "choose temporal_decline. "

            "For largest growth across consecutive periods, "
            "choose temporal_growth. "

            "For highest or lowest period, "
            "choose temporal_ranking. "

            "For quarterly decline by product, region or segment, "
            "choose quarterly_segment_decline. "

            "Always preserve the requested time granularity. "
            "Calendar quarter means time_grain=quarter. "

            "Never convert quarterly aggregation into an overall total. "

            "For temporal operations, aggregation must be sum or mean. "
            "If another aggregation is requested, choose unsupported. "

            "Set include_partial=false unless the user explicitly "
            "requests partial periods. "

            "For highest or lowest period use direction "
            "highest or lowest respectively. "

            "If required columns cannot be mapped or the requested "
            "operation cannot be represented, choose unsupported "
            "and explain the limitation in clarification. "

            "Never calculate values yourself. "
            "Deterministic Python will execute the plan.\n\n"

            f"Question: {question}\n"
            f"Dataset schema: "
            f"{json.dumps(_schema_context(df), ensure_ascii=False)}"
        )

        response = client.models.generate_content(
            model=os.getenv(
                "GEMINI_MODEL",
                "gemini-3.8-flash"
            ),
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_json_schema=PLAN_SCHEMA,
                temperature=0.1,
                max_output_tokens=700,
            ),
        )

        raw = getattr(response, "text", None)

        if not raw:
            return None

        plan = json.loads(raw)

        return validate_plan(plan, df)

    except Exception:
        # Gemini is optional.
        # Planner failure must not crash the application.
        return None

    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass


# ==========================================================
# PLAN VALIDATION
# ==========================================================

def validate_plan(
    plan: dict[str, Any],
    df: pd.DataFrame
) -> dict[str, Any] | None:

    if not isinstance(plan, dict):
        return None

    allowed_ops = {
        "aggregate",
        "ranking",
        "grouped_aggregate",
        "trend",
        "quarter_decline_by_segment",
        "comparison",
        "relationship",
        "unsupported",
    }

    allowed_ops.update(SUPPORTED_OPERATIONS)

    op = plan.get("operation")

    if op not in allowed_ops:
        return None

    # Validate all referenced dataset columns.
    for key in ("metric", "dimension", "date_column"):

        value = plan.get(key, "")

        if not isinstance(value, str):
            return None

        if value and value not in df.columns:
            return None

    metric = plan.get("metric", "")
    dimension = plan.get("dimension", "")
    date_col = plan.get("date_column", "")

    # Operations requiring a metric.
    if op in {
        "aggregate",
        "ranking",
        "grouped_aggregate",
        "trend",
        "quarter_decline_by_segment",
    } and (
        not metric or metric not in df.columns
    ):
        return None

    # Operations requiring a dimension.
    if op in {
        "ranking",
        "grouped_aggregate",
        "quarter_decline_by_segment",
    } and (
        not dimension or dimension not in df.columns
    ):
        return None

    # Operations requiring a date column.
    if op in {
        "trend",
        "quarter_decline_by_segment",
    } and (
        not date_col or date_col not in df.columns
    ):
        return None

    # Legacy quarterly operation validation.
    if op == "quarter_decline_by_segment":

        if plan.get("time_grain") != "quarter":
            return None

        if plan.get("direction") not in {
            "decrease",
            "either",
        }:
            return None

    # STEP 82 - Temporal validation.
    # Fixed indentation: this block is now reachable.
    if op in SUPPORTED_OPERATIONS:

        if not metric or not date_col:
            return None

        if plan.get("aggregation") not in {
            "sum",
            "mean",
        }:
            return None

        if plan.get("time_grain") not in {
            "day",
            "week",
            "month",
            "quarter",
            "year",
        }:
            return None

        if op == "quarterly_segment_decline":

            if not dimension:
                return None

            if plan.get("time_grain") != "quarter":
                return None

        if op == "temporal_ranking":

            if plan.get("direction") not in {
                "highest",
                "lowest",
                "increase",
                "decrease",
            }:
                return None

    return plan


# ==========================================================
# LEGACY QUARTERLY DECLINE ENGINE
# ==========================================================

def _quarter_decline(
    df: pd.DataFrame,
    plan: dict[str, Any],
    run_id: str,
    output_root: Path
) -> dict[str, Any]:

    metric = plan["metric"]
    dimension = plan["dimension"]
    date_col = plan["date_column"]

    work = df[
        [metric, dimension, date_col]
    ].copy()

    work[metric] = pd.to_numeric(
        work[metric],
        errors="coerce"
    )

    work[date_col] = pd.to_datetime(
        work[date_col],
        errors="coerce",
        format="mixed"
    )

    work = work.dropna(
        subset=[metric, dimension, date_col]
    )

    if work.empty:
        raise ValueError(
            "There are no valid date, segment and metric "
            "values to calculate quarterly revenue movement."
        )

    work["_year"] = work[date_col].dt.year
    work["_quarter"] = work[date_col].dt.quarter

    work["_period_key"] = (
        work["_year"] * 4 + work["_quarter"]
    )

    work["quarter"] = (
        "Q"
        + work["_quarter"].astype(str)
        + " "
        + work["_year"].astype(str)
    )

    grouped = (
        work.groupby(
            [dimension, "_period_key", "quarter"],
            dropna=False
        )[metric]
        .sum()
        .reset_index()
        .sort_values("_period_key")
    )

    grouped["previous_value"] = (
        grouped.groupby(dimension)[metric].shift(1)
    )

    grouped["change"] = (
        grouped[metric]
        - grouped["previous_value"]
    )

    grouped["change_percent"] = grouped.apply(
        lambda row: (
            row["change"]
            / abs(row["previous_value"])
            * 100
        )
        if (
            pd.notna(row["previous_value"])
            and row["previous_value"] != 0
        )
        else None,
        axis=1,
    )

    changes = grouped.dropna(
        subset=["previous_value"]
    ).copy()

    if changes.empty:
        raise ValueError(
            "At least two quarters are required "
            "for quarter-over-quarter comparison."
        )

    declines = changes[
        changes["change"] < 0
    ].sort_values(
        "change_percent",
        ascending=True
    )

    worst = (
        declines.iloc[0]
        if not declines.empty
        else None
    )

    quarter_rows = [
        {
            "segment": str(row[dimension]),
            "quarter": str(row["quarter"]),
            "value": float(row[metric]),
            "previous_value": (
                float(row["previous_value"])
                if pd.notna(row["previous_value"])
                else None
            ),
            "change": (
                float(row["change"])
                if pd.notna(row["change"])
                else None
            ),
            "change_percent": (
                float(row["change_percent"])
                if pd.notna(row["change_percent"])
                else None
            ),
        }
        for _, row in grouped.iterrows()
    ]

    if worst is not None:

        answer = (
            f"{worst[dimension]} had the largest "
            f"quarter-over-quarter {metric} decline: "
            f"{abs(float(worst['change_percent'])):.2f}% "
            f"from {worst['previous_value']:,.2f} "
            f"in the previous quarter to "
            f"{worst[metric]:,.2f} "
            f"in {worst['quarter']}."
        )

    else:

        answer = (
            f"No quarter-over-quarter {metric} "
            f"declines were found across the "
            f"available {dimension} groups."
        )

    # Generate animated quarterly chart.
    chart_frame = grouped[
        [dimension, "quarter", metric]
    ].copy()

    fig = px.line(
        chart_frame,
        x="quarter",
        y=metric,
        color=dimension,
        markers=True,
        title=f"Quarterly {metric} by {dimension}",
    )

    chart_dir = output_root / "questions"

    chart_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    from app.visualization.chart_export import (
        write_animated_chart,
    )

    chart_path = chart_dir / (
        f"question_quarterly_"
        f"{len(list(chart_dir.glob('question_*.html'))) + 1}"
        ".html"
    )

    write_animated_chart(fig, chart_path)

    chart_url = (
        f"/outputs/runs/{run_id}/questions/"
        f"{chart_path.name}"
    )

    return {
        "question": "",
        "intent": "quarterly_segment_decline",
        "answer": answer,
        "grounded": True,

        "evidence": {
            "metric": metric,
            "dimension": dimension,
            "date_column": date_col,
            "period": "quarter",

            "largest_decline": (
                None
                if worst is None
                else {
                    "segment": str(worst[dimension]),
                    "quarter": str(worst["quarter"]),
                    "change": float(worst["change"]),
                    "change_percent": float(
                        worst["change_percent"]
                    ),
                    "previous_value": float(
                        worst["previous_value"]
                    ),
                    "current_value": float(worst[metric]),
                }
            ),

            "quarterly_values": quarter_rows,
        },

        "chart": {
            "url": chart_url,
            "title": f"Quarterly {metric} by {dimension}",
            "type": "line",
        },

        "note": (
            "Quarterly totals and changes are calculated "
            "from the active dataset. A decline is an "
            "observed movement, not proof of its cause."
        ),

        "plan": [
            {
                "step": 1,
                "question": (
                    "Map metric, segment and date columns"
                ),
                "intent": "schema_mapping",
                "status": "completed",
            },
            {
                "step": 2,
                "question": (
                    "Aggregate the metric by segment and quarter"
                ),
                "intent": "quarterly_aggregation",
                "status": "completed",
            },
            {
                "step": 3,
                "question": (
                    "Calculate quarter-over-quarter "
                    "changes and rank declines"
                ),
                "intent": "decline_detection",
                "status": "completed",
            },
        ],
    }


# ==========================================================
# DETERMINISTIC PLAN EXECUTION
# ==========================================================

def _execute_plan(
    question: str,
    plan: dict[str, Any],
    df: pd.DataFrame,
    run_id: str,
    output_root: Path
) -> dict[str, Any]:

    op = plan["operation"]

    frequency_map = {
        "day": "daily",
        "week": "weekly",
        "month": "monthly",
        "quarter": "quarterly",
        "year": "yearly",
    }

    time_grain = plan.get(
        "time_grain",
        "none"
    )

    temporal_operation = None

    if op in SUPPORTED_OPERATIONS:

        temporal_operation = op

    elif op == "quarter_decline_by_segment":

        temporal_operation = "quarterly_segment_decline"
        time_grain = "quarter"

    elif time_grain in frequency_map:

        temporal_operation = {
            "aggregate": "temporal_aggregate",
            "grouped_aggregate": "temporal_aggregate",
            "trend": "temporal_trend",
            "ranking": "temporal_ranking",
        }.get(op)

    # Execute temporal operations using the temporal engine.
    if temporal_operation:

        if time_grain not in frequency_map:
            raise ValueError(
                "Invalid temporal frequency."
            )

        temporal_plan = {
            **plan,
            "operation": temporal_operation,
            "frequency": frequency_map[time_grain],
        }

        result = execute_temporal_plan(
            df,
            temporal_plan,
            run_id,
            output_root,
        )

        result["question"] = question

        result["ai_assistance"] = {
            "planner": "Gemini",
            "execution": "deterministic_python",
            "grounding": "active_dataset",
        }

        return result

    # Unsupported operations.
    if op == "unsupported":

        raise ValueError(
            plan.get("clarification")
            or (
                "I couldn't map the question "
                "to the available dataset columns."
            )
        )

    if op == "quarter_decline_by_segment":

        result = _quarter_decline(
            df,
            plan,
            run_id,
            output_root
        )

    else:

        metric = plan.get("metric", "")
        dimension = plan.get("dimension", "")
        date_col = plan.get("date_column", "")

        if op == "aggregate":

            routed_question = (
                f"What is the "
                f"{plan.get('aggregation', 'sum')} "
                f"{metric}?"
            )

        elif op == "ranking":

            direction = (
                "lowest"
                if plan.get("direction") in {
                    "decrease",
                    "lowest",
                }
                else "highest"
            )

            routed_question = (
                f"Which {dimension} has the "
                f"{direction} {metric}?"
            )

        elif op == "grouped_aggregate":

            routed_question = (
                f"What is the total "
                f"{metric} by {dimension}?"
            )

        elif op == "trend":

            routed_question = (
                f"Show the {metric} trend over time "
                f"using {date_col}."
            )

        elif op == "comparison":

            routed_question = (
                f"Compare {metric} by {dimension}."
            )

        else:

            routed_question = question

        result = answer_complex_question(
            df,
            routed_question,
            run_id,
            output_root
        )

    result["question"] = question

    result["ai_assistance"] = {
        "planner": "Gemini",
        "execution": "deterministic_python",
        "grounding": "active_dataset",
    }

    return result


# ==========================================================
# GEMINI GROUNDED EXPLANATION
# ==========================================================

def add_grounded_explanation(
    question: str,
    result: dict[str, Any]
) -> None:

    """
    Generate explanations from computed evidence only.
    Never alter deterministic numerical answers.
    """

    if (
        not _gemini_enabled()
        or not result.get("grounded")
    ):
        return

    client = None

    try:

        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=os.environ["GEMINI_API_KEY"]
        )

        schema = {
            "type": "OBJECT",
            "properties": {
                "explanation": {
                    "type": "STRING"
                },
                "next_step": {
                    "type": "STRING"
                },
            },
            "required": [
                "explanation",
                "next_step",
            ],
        }

        evidence = result.get("evidence") or {}

        evidence_text = json.dumps(
            evidence,
            ensure_ascii=False,
            default=str
        )[:12000]

        prompt = (
            "Explain this data-analysis result to a "
            "business user in clear, concise language. "

            "Use only the supplied computed answer "
            "and evidence. Do not invent numbers, "
            "causes, facts, or columns. "

            "If the evidence only shows association "
            "or change, explicitly avoid causal claims. "

            "Return a short explanation and one "
            "practical next step.\n"

            f"Question: {question}\n"
            f"Computed answer: "
            f"{result.get('answer', '')}\n"
            f"Evidence: {evidence_text}"
        )

        response = client.models.generate_content(
            model=os.getenv(
                "GEMINI_MODEL",
                "gemini-3.8-flash"
            ),
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_json_schema=schema,
                temperature=0.2,
                max_output_tokens=350,
            ),
        )

        payload = json.loads(
            response.text or "{}"
        )

        explanation = payload.get("explanation")
        next_step = payload.get("next_step")

        if (
            isinstance(explanation, str)
            and explanation.strip()
        ):
            result["ai_explanation"] = (
                explanation.strip()
            )

        if (
            isinstance(next_step, str)
            and next_step.strip()
        ):
            result["ai_next_step"] = (
                next_step.strip()
            )

    except Exception:
        # Keep the deterministic answer if Gemini fails.
        return

    finally:

        if client is not None:

            try:
                client.close()
            except Exception:
                pass


# ==========================================================
# STEP 84A - HYBRID ANALYST WITH SAFE FALLBACK
# ==========================================================

def answer_hybrid_question(
    df: pd.DataFrame,
    question: str,
    run_id: str,
    output_root: str | Path
) -> dict[str, Any]:

    """
    Gemini interprets natural-language questions.
    Deterministic Python performs all calculations.
    Existing rule engine remains the safe fallback.
    """

    root = Path(output_root)
    # STEP 84A - Direct dataset intelligence routing
    dataset_result = answer_dataset_question(
        df,
        question
    )

    if dataset_result is not None:

        result = answer_complex_question(
            df,
            question,
            run_id,
            root
        )

        result["ai_assistance"] = {
            "planner": "dataset_intelligence",
            "execution": "deterministic_python",
            "grounding": "active_dataset",
            "gemini_status": "not_required",
        }
        return result

    # CRITICAL FIX:
    # Initialize before any conditional execution.
    fallback_error = ""

    plan = create_gemini_plan(
        question,
        df
    )

    print("DEBUG HYBRID PLAN:", plan)

    # Execute Gemini-generated plan.
    if plan is not None:

        try:

            result = _execute_plan(
                question,
                plan,
                df,
                run_id,
                root
            )

            add_grounded_explanation(
                question,
                result
            )

            return result

        except ValueError as exc:

            # Preserve temporal analytical safety.
            if (
                plan.get("operation")
                in SUPPORTED_OPERATIONS

                or plan.get("operation")
                == "quarter_decline_by_segment"

                or plan.get("time_grain") in {
                    "day",
                    "week",
                    "month",
                    "quarter",
                    "year",
                }
            ):
                raise

            fallback_error = str(exc)

        except Exception as exc:

            # Never silently fall back for temporal
            # operations that could produce wrong totals.
            if (
                plan.get("operation")
                in SUPPORTED_OPERATIONS

                or plan.get("operation")
                == "quarter_decline_by_segment"

                or plan.get("time_grain") in {
                    "day",
                    "week",
                    "month",
                    "quarter",
                    "year",
                }
            ):
                raise

            fallback_error = str(exc)

    # ======================================================
    # STEP 82D - TEMPORAL FALLBACK SAFETY
    # ======================================================

    temporal_pattern = (
        r"\b(daily|weekly|monthly|quarterly|yearly|"
        r"annual|quarter|quarters|month|months|"
        r"week|weeks|year|years|q[1-4]|"
        r"quarter-over-quarter|month-over-month|"
        r"year-over-year|over time|"
        r"time series|trend)\b"
    )

    if re.search(
        temporal_pattern,
        question.lower()
    ):

        raise ValueError(
            "The temporal question could not be safely "
            "processed. Please retry when the AI planner "
            "is available."
        )

    # ======================================================
    # EXISTING DETERMINISTIC FALLBACK
    # ======================================================

    try:

        result = answer_complex_question(
            df,
            question,
            run_id,
            root
        )

        result["ai_assistance"] = {
            "planner": "existing_rule_engine",
            "execution": "deterministic_python",
            "gemini_status": (
                "not_configured_or_unavailable"
                if plan is None
                else "plan_execution_failed"
            ),
        }

        return result

    except ValueError as exc:

        if fallback_error:

            raise ValueError(
                "Gemini's plan could not be executed "
                f"({fallback_error}); "
                "existing analysis engine also could "
                f"not map the question: {exc}"
            ) from exc

        raise
