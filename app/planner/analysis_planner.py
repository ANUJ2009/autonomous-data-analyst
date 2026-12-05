import pandas as pd
import numpy as np


def detect_identifier_columns(df: pd.DataFrame) -> list:
    identifiers = []

    for column in df.columns:
        name = str(column).lower().strip()

        if (
            name == "id"
            or name.endswith("_id")
            or name.endswith("id")
            or "identifier" in name
        ):
            identifiers.append(column)

    return identifiers


def detect_date_columns(df: pd.DataFrame) -> list:
    detected = []

    for column in df.columns:
        series = df[column]

        if pd.api.types.is_datetime64_any_dtype(series):
            detected.append(column)
            continue

        name = str(column).lower().strip()
        name_hint = any(
            token in name
            for token in (
                "date",
                "time",
                "timestamp",
                "created_at",
                "updated_at",
            )
        )

        if (
            pd.api.types.is_object_dtype(series)
            or pd.api.types.is_string_dtype(series)
        ):
            sample = series.dropna().astype(str).str.strip().head(100)

            if sample.empty:
                continue

            parsed = pd.to_datetime(
                sample,
                errors="coerce",
                format="mixed",
            )

            rate = parsed.notna().mean()

            if rate >= 0.8 or (name_hint and rate >= 0.5):
                detected.append(column)

    return detected


def get_numeric_columns(df: pd.DataFrame) -> list:
    identifiers = set(detect_identifier_columns(df))

    return [
        column
        for column in df.select_dtypes(include=np.number).columns
        if column not in identifiers
    ]


def get_categorical_columns(df: pd.DataFrame) -> list:
    identifiers = set(detect_identifier_columns(df))
    dates = set(detect_date_columns(df))

    return [
        column
        for column in df.select_dtypes(
            include=["object", "category", "bool"]
        ).columns
        if column not in identifiers and column not in dates
    ]


def infer_measure_roles(df: pd.DataFrame) -> dict:
    """Infer likely business metric roles from column names and values."""
    numeric = get_numeric_columns(df)

    roles = {
        "revenue": [],
        "cost": [],
        "profit": [],
        "discount": [],
        "quantity": [],
        "other_metrics": [],
    }

    for column in numeric:
        name = str(column).lower().replace("_", " ")

        if any(token in name for token in ("revenue", "sales", "turnover")):
            roles["revenue"].append(column)
        elif any(token in name for token in ("cost", "expense")):
            roles["cost"].append(column)
        elif any(token in name for token in ("profit", "income", "earnings")):
            roles["profit"].append(column)
        elif any(token in name for token in ("discount", "discount rate")):
            roles["discount"].append(column)
        elif any(token in name for token in ("quantity", "qty", "units")):
            roles["quantity"].append(column)
        else:
            roles["other_metrics"].append(column)

    return roles


def build_analysis_tasks(df: pd.DataFrame) -> list:
    dates = detect_date_columns(df)
    numeric = get_numeric_columns(df)
    categorical = get_categorical_columns(df)
    roles = infer_measure_roles(df)

    tasks = []

    # Core business metric analysis.
    for revenue in roles["revenue"]:
        if dates:
            tasks.append({
                "priority": "high",
                "tool": "eda",
                "task": "trend_analysis",
                "variables": {
                    "date": dates[0],
                    "metric": revenue,
                },
                "question": f"How has {revenue} changed over time?",
            })

        if categorical:
            tasks.append({
                "priority": "high",
                "tool": "eda",
                "task": "group_analysis",
                "variables": {
                    "dimension": categorical[0],
                    "metric": revenue,
                },
                "question": (
                    f"Which {categorical[0]} groups contribute most to {revenue}?"
                ),
            })

    # Cost/profit relationships.
    for revenue in roles["revenue"]:
        for cost in roles["cost"]:
            tasks.append({
                "priority": "high",
                "tool": "statistics",
                "task": "correlation_and_regression",
                "variables": {
                    "x": cost,
                    "y": revenue,
                },
                "question": f"What is the relationship between {cost} and {revenue}?",
            })

    # Discount relationships.
    for discount in roles["discount"]:
        for revenue in roles["revenue"]:
            tasks.append({
                "priority": "high",
                "tool": "statistics",
                "task": "correlation_and_regression",
                "variables": {
                    "x": discount,
                    "y": revenue,
                },
                "question": (
                    f"Is {discount} associated with {revenue}, "
                    "and how strong is the relationship?"
                ),
            })

    # Category comparisons.
    for dimension in categorical[:3]:
        for metric in numeric[:3]:
            tasks.append({
                "priority": "medium",
                "tool": "visualization",
                "task": "category_comparison",
                "variables": {
                    "dimension": dimension,
                    "metric": metric,
                },
                "question": f"How does {metric} differ across {dimension}?",
            })

    # Numeric relationships.
    if len(numeric) >= 2:
        tasks.append({
            "priority": "medium",
            "tool": "visualization",
            "task": "relationship",
            "variables": {
                "x": numeric[0],
                "y": numeric[1],
            },
            "question": (
                f"Visualize the relationship between {numeric[0]} and {numeric[1]}."
            ),
        })

    # Distribution checks.
    for metric in numeric[:3]:
        tasks.append({
            "priority": "medium",
            "tool": "visualization",
            "task": "distribution",
            "variables": {
                "metric": metric,
            },
            "question": f"What does the distribution of {metric} look like?",
        })

    # Data-quality awareness.
    tasks.append({
        "priority": "high",
        "tool": "quality",
        "task": "quality_check",
        "variables": {},
        "question": "Are there data-quality issues that could affect the analysis?",
    })

    # Deduplicate tasks while preserving order.
    seen = set()
    unique_tasks = []

    for task in tasks:
        key = (
            task["tool"],
            task["task"],
            tuple(sorted(task["variables"].items())),
        )

        if key not in seen:
            seen.add(key)
            unique_tasks.append(task)

    return unique_tasks


def build_analysis_plan(df: pd.DataFrame) -> dict:
    roles = infer_measure_roles(df)

    return {
        "planner_version": "1.0",
        "dataset": {
            "rows": len(df),
            "columns": len(df.columns),
            "date_columns": detect_date_columns(df),
            "numeric_columns": get_numeric_columns(df),
            "categorical_columns": get_categorical_columns(df),
            "identifier_columns": detect_identifier_columns(df),
        },
        "semantic_roles": roles,
        "tasks": build_analysis_tasks(df),
    }


def summarize_plan(plan: dict) -> dict:
    tasks = plan["tasks"]

    return {
        "total_tasks": len(tasks),
        "high_priority": sum(
            task["priority"] == "high"
            for task in tasks
        ),
        "medium_priority": sum(
            task["priority"] == "medium"
            for task in tasks
        ),
        "tools": sorted(set(task["tool"] for task in tasks)),
    }
