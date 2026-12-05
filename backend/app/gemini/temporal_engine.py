
from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

import pandas as pd
import numpy as np
import plotly.express as px

from app.visualization.chart_export import write_animated_chart


# STEP 82D.2: Deterministic Temporal Analysis Engine

PERIOD_MAP = {
    "daily": "D",
    "weekly": "W",
    "monthly": "M",
    "quarterly": "Q",
    "yearly": "Y",
}

SUPPORTED_OPERATIONS = {
    "temporal_aggregate",
    "temporal_trend",
    "temporal_decline",
    "temporal_growth",
    "temporal_ranking",
    "quarterly_segment_decline",
}


def _validate_columns(
    df: pd.DataFrame,
    metric: str,
    date_column: str,
    dimension: str | None,
) -> None:

    required = [metric, date_column]

    if dimension:
        required.append(dimension)

    for column in required:
        if column not in df.columns:
            raise ValueError(
                f"Column '{column}' does not exist in the dataset."
            )

    if len(set(required)) != len(required):
        raise ValueError(
            "Metric, date and dimension must be distinct columns."
        )


def _period_label(period, frequency: str) -> str:

    if frequency == "quarterly":
        return f"Q{period.quarter} {period.year}"

    if frequency == "monthly":
        return period.start_time.strftime("%b %Y")

    if frequency == "yearly":
        return str(period.year)

    return str(period)


def _prepare_data(
    df: pd.DataFrame,
    metric: str,
    date_column: str,
    dimension: str | None,
    frequency: str,
) -> pd.DataFrame:

    columns = [date_column, metric]

    if dimension:
        columns.append(dimension)

    work = df[columns].copy()

    # Internal names avoid conflicts with dataset columns.
    work.columns = (
        ["_date", "_value", "_segment"]
        if dimension
        else ["_date", "_value"]
    )

    work["_date"] = pd.to_datetime(
        work["_date"],
        errors="coerce",
        format="mixed",
    )

    work["_value"] = pd.to_numeric(
        work["_value"],
        errors="coerce",
    ).replace([np.inf, -np.inf], np.nan)

    work = work.dropna(
        subset=["_date", "_value"]
    )

    if dimension:
        work = work.dropna(subset=["_segment"])
        work["_segment"] = work["_segment"].astype(str)

    if work.empty:
        raise ValueError(
            "No valid date and metric records were found."
        )

    work["_period"] = work["_date"].dt.to_period(
        PERIOD_MAP[frequency]
    )

    return work


def _coverage_information(
    work: pd.DataFrame,
    frequency: str,
) -> dict[str, Any]:

    first_date = work["_date"].min()
    last_date = work["_date"].max()

    observed = sorted(
        work["_period"].unique()
    )

    expected = pd.period_range(
        start=observed[0],
        end=observed[-1],
        freq=PERIOD_MAP[frequency],
    )

    missing = [
        _period_label(p, frequency)
        for p in expected
        if p not in observed
    ]

    boundary_periods = []

    if first_date.normalize() > observed[0].start_time.normalize():
        boundary_periods.append(
            _period_label(observed[0], frequency)
        )

    if last_date.normalize() < observed[-1].end_time.normalize():
        boundary_periods.append(
            _period_label(observed[-1], frequency)
        )

    return {
        "first_date": str(first_date.date()),
        "last_date": str(last_date.date()),
        "available_periods": [
            _period_label(p, frequency)
            for p in observed
        ],
        "missing_periods": missing,
        "potentially_partial_periods": list(
            dict.fromkeys(boundary_periods)
        ),
        "coverage_verified": False,
    }


def _aggregate_periods(
    work: pd.DataFrame,
    dimension: str | None,
    aggregation: str,
) -> pd.DataFrame:

    group_columns = ["_period"]

    if dimension:
        group_columns.append("_segment")

    grouped = (
        work.groupby(group_columns)["_value"]
        .agg(aggregation)
        .reset_index()
    )

    if dimension:
        grouped = grouped.sort_values(
            ["_segment", "_period"]
        )

        groups = grouped.groupby("_segment")

        grouped["_previous"] = (
            groups["_value"].shift(1)
        )

        grouped["_previous_period"] = (
            groups["_period"].shift(1)
        )

    else:
        grouped = grouped.sort_values("_period")

        grouped["_previous"] = (
            grouped["_value"].shift(1)
        )

        grouped["_previous_period"] = (
            grouped["_period"].shift(1)
        )

    # Do not compare non-consecutive periods.
    consecutive = (
        grouped["_period"] - 1
        == grouped["_previous_period"]
    )

    grouped.loc[
        ~consecutive, "_previous"
    ] = np.nan

    grouped["_change"] = (
        grouped["_value"] - grouped["_previous"]
    )

    # Percentage growth is only defined here
    # for positive previous values.
    grouped["_change_percent"] = (
        grouped["_change"]
        / grouped["_previous"].where(
            grouped["_previous"] > 0
        )
        * 100
    )

    return grouped


def _number(value) -> float | None:

    if pd.isna(value):
        return None

    value = float(value)

    return value if np.isfinite(value) else None


def _build_chart(
    grouped: pd.DataFrame,
    metric: str,
    dimension: str | None,
    frequency: str,
    aggregation: str,
    run_id: str,
    output_root: str | Path,
) -> dict[str, Any]:

    chart_data = grouped.copy()

    chart_data["period"] = (
        chart_data["_period"].dt.start_time
    )

    chart_data["value"] = chart_data["_value"]

    title = (
        f"{frequency.title()} "
        f"{aggregation} of {metric}"
    )

    if dimension:
        title += f" by {dimension}"

    fig = px.line(
        chart_data,
        x="period",
        y="value",
        color="_segment" if dimension else None,
        markers=True,
        title=title,
        labels={
            "period": "Period",
            "value": metric,
            "_segment": dimension or "Segment",
        },
    )

    fig.update_traces(
        line=dict(width=3),
        marker=dict(size=7),
        connectgaps=False,
    )

    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="#f5f7ff",
        plot_bgcolor="#eef2ff",
        font=dict(
            family="Arial",
            color="#24304a",
        ),
        hovermode="x unified",
        margin=dict(l=55, r=30, t=65, b=55),
        autosize=True,
    )

    directory = Path(output_root) / "questions"
    directory.mkdir(parents=True, exist_ok=True)

    filename = f"temporal_{uuid4().hex[:12]}.html"
    path = directory / filename

    write_animated_chart(fig, path)

    return {
        "url": (
            f"/outputs/runs/{run_id}"
            f"/questions/{filename}"
        ),
        "title": title,
        "type": "line",
    }


def execute_temporal_plan(
    df: pd.DataFrame,
    plan: dict[str, Any],
    run_id: str,
    output_root: str | Path,
) -> dict[str, Any]:

    operation = plan.get(
        "operation",
        "temporal_aggregate",
    )

    metric = plan.get("metric")
    date_column = plan.get("date_column")
    dimension = plan.get("dimension")

    frequency = plan.get(
        "frequency",
        "monthly",
    )

    aggregation = plan.get(
        "aggregation",
        "sum",
    )

    direction = plan.get(
        "direction",
        "highest",
    )

    include_partial = (
        plan.get("include_partial", False) is True
    )

    if operation not in SUPPORTED_OPERATIONS:
        raise ValueError(
            f"Unsupported temporal operation: {operation}"
        )

    if frequency not in PERIOD_MAP:
        raise ValueError(
            f"Unsupported frequency: {frequency}"
        )

    if aggregation not in {"sum", "mean"}:
        raise ValueError(
            "Aggregation must be sum or mean."
        )

        if operation == "temporal_ranking":
         if direction not in {"highest", "lowest"}:
            raise ValueError(
                "Direction must be highest or lowest."
            )

    if not metric or not date_column:
        raise ValueError(
            "A metric and date column are required."
        )

    if operation == "quarterly_segment_decline":
        frequency = "quarterly"

        if not dimension:
            raise ValueError(
                "Segment decline requires a dimension."
            )

    _validate_columns(
        df, metric, date_column, dimension
    )

    work = _prepare_data(
        df,
        metric,
        date_column,
        dimension,
        frequency,
    )

    coverage = _coverage_information(
        work,
        frequency,
    )

    grouped = _aggregate_periods(
        work,
        dimension,
        aggregation,
    )

    grouped["period"] = grouped["_period"].apply(
        lambda p: _period_label(p, frequency)
    )

    partial = coverage[
        "potentially_partial_periods"
    ]

    eligible = grouped.copy()

    if not include_partial:

        previous_labels = eligible[
            "_previous_period"
        ].apply(
            lambda p: _period_label(p, frequency)
            if pd.notna(p)
            else None
        )

        eligible = eligible[
            ~eligible["period"].isin(partial)
            & ~previous_labels.isin(partial)
        ]

    rows = []

    for _, row in grouped.iterrows():

        record = {
            "period": row["period"],
            "value": _number(row["_value"]),
            "previous_value": _number(
                row["_previous"]
            ),
            "change": _number(row["_change"]),
            "change_percent": _number(
                row["_change_percent"]
            ),
            "potentially_partial": (
                row["period"] in partial
            ),
        }

        if dimension:
            record["segment"] = row["_segment"]

        rows.append(record)

    answer = (
        f"Calculated {frequency} {aggregation} "
        f"of {metric} across "
        f"{grouped['_period'].nunique()} observed periods."
    )

    selected = None

    if operation in {
        "temporal_decline",
        "temporal_growth",
        "quarterly_segment_decline",
    }:

        candidates = eligible.dropna(
            subset=["_change_percent"]
        )

        is_decline = operation in {
            "temporal_decline",
            "quarterly_segment_decline",
        }

        if is_decline:
            candidates = candidates[
                candidates["_change_percent"] < 0
            ]
        else:
            candidates = candidates[
                candidates["_change_percent"] > 0
            ]

        if candidates.empty:

            answer = (
                "No qualifying "
                f"{'decline' if is_decline else 'growth'} "
                "was found among eligible consecutive periods. "
                "Check data coverage and previous values."
            )

        else:

            index = (
                candidates["_change_percent"].idxmin()
                if is_decline
                else candidates["_change_percent"].idxmax()
            )

            selected = candidates.loc[index]

            subject = (
                str(selected["_segment"])
                if dimension
                else metric
            )

            change_type = (
                "decline" if is_decline else "growth"
            )

            answer = (
                f"{subject} recorded the largest percentage "
                f"{change_type} of "
                f"{abs(selected['_change_percent']):.2f}% "
                f"in {selected['period']}, "
                f"from {selected['_previous']:,.2f} "
                f"to {selected['_value']:,.2f}."
            )

    elif operation == "temporal_ranking":

        ranking = grouped.copy()

        if not include_partial:
            ranking = ranking[
                ~ranking["period"].isin(partial)
            ]

        if ranking.empty:
            answer = "No eligible periods are available."
        else:
            index = (
                ranking["_value"].idxmax()
                if direction == "highest"
                else ranking["_value"].idxmin()
            )

            selected = ranking.loc[index]

            segment = (
                f" for {selected['_segment']}"
                if dimension
                else ""
            )

            answer = (
                f"{selected['period']} recorded the "
                f"{direction} {metric}{segment}, "
                f"with a value of "
                f"{selected['_value']:,.2f}."
            )

    elif operation in {
        "temporal_aggregate",
        "temporal_trend",
    }:

        details = []

        for row in rows[:24]:

            label = row["period"]

            if dimension:
                label += f" ({row['segment']})"

            details.append(
                f"{label}: {row['value']:,.2f}"
            )

        answer += " " + "; ".join(details) + "."

        if len(rows) > 24:
            answer += (
                " Additional values are available "
                "in the structured evidence."
            )

    warnings = []

    if partial:
        warnings.append(
            "Potentially partial periods: "
            + ", ".join(partial)
            + "."
        )

    if coverage["missing_periods"]:
        warnings.append(
            "Missing periods: "
            + ", ".join(coverage["missing_periods"])
            + ". Missing data is not treated as zero."
        )

    if partial and not include_partial:
        warnings.append(
            "Potentially partial periods are excluded "
            "from decline, growth and ranking selection."
        )

    warnings.append(
        "Transaction dates alone cannot verify "
        "complete reporting coverage."
    )

    chart = _build_chart(
        grouped,
        metric,
        dimension,
        frequency,
        aggregation,
        run_id,
        output_root,
    )

    evidence = {
        "metric": metric,
        "date_column": date_column,
        "dimension": dimension,
        "frequency": frequency,
        "aggregation": aggregation,
        "periods": rows,
        "coverage": coverage,
        "include_partial": include_partial,
    }

    if selected is not None:

        evidence["selected_period"] = (
            selected["period"]
        )

        evidence["selected_value"] = _number(
            selected["_value"]
        )

        evidence["selected_change_percent"] = _number(
            selected["_change_percent"]
        )

        if dimension:
            evidence["selected_segment"] = (
                selected["_segment"]
            )

    return {
        "intent": operation,
        "answer": answer,
        "evidence": evidence,
        "chart": chart,
        "grounded": True,
        "warnings": warnings,
        "note": " ".join(warnings),
    }
