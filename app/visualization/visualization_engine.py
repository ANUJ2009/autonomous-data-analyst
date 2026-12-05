import pandas as pd
import numpy as np
import plotly.express as px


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
            for token in ("date", "time", "timestamp", "created_at", "updated_at")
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

            if parsed.notna().mean() >= 0.8 or (
                name_hint and parsed.notna().mean() >= 0.5
            ):
                detected.append(column)

    return detected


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


def numeric_columns(df: pd.DataFrame) -> list:
    identifiers = set(detect_identifier_columns(df))

    return [
        column
        for column in df.select_dtypes(include=np.number).columns
        if column not in identifiers
    ]


def categorical_columns(df: pd.DataFrame) -> list:
    dates = set(detect_date_columns(df))
    identifiers = set(detect_identifier_columns(df))

    return [
        column
        for column in df.select_dtypes(
            include=["object", "category", "bool"]
        ).columns
        if column not in dates and column not in identifiers
    ]


def choose_chart(
    df: pd.DataFrame,
    x: str | None = None,
    y: str | None = None,
) -> dict:
    """Choose a chart type from the semantic roles of columns."""
    dates = set(detect_date_columns(df))
    nums = set(numeric_columns(df))
    cats = set(categorical_columns(df))

    if x in dates and y in nums:
        return {
            "chart_type": "line",
            "reason": "A date/time variable and numeric measure are present.",
            "x": x,
            "y": y,
        }

    if x in cats and y in nums:
        return {
            "chart_type": "bar",
            "reason": "A categorical variable is being compared against a numeric measure.",
            "x": x,
            "y": y,
        }

    if x in nums and y in nums:
        return {
            "chart_type": "scatter",
            "reason": "Two numeric variables can be examined for a relationship.",
            "x": x,
            "y": y,
        }

    if x in cats and y is None:
        return {
            "chart_type": "bar",
            "reason": "A categorical distribution is best shown as bars.",
            "x": x,
            "y": None,
        }

    return {
        "chart_type": "table",
        "reason": "No suitable automatic chart pairing was found.",
        "x": x,
        "y": y,
    }


def create_line_chart(
    df: pd.DataFrame,
    date_column: str,
    value_column: str,
):
    temp = df[[date_column, value_column]].copy()
    temp[date_column] = pd.to_datetime(
        temp[date_column],
        errors="coerce",
        format="mixed",
    )
    temp[value_column] = pd.to_numeric(
        temp[value_column],
        errors="coerce",
    )
    temp = temp.dropna()

    temp = (
        temp.groupby(date_column, as_index=False)[value_column]
        .sum()
        .sort_values(date_column)
    )

    return px.line(
        temp,
        x=date_column,
        y=value_column,
        markers=True,
        title=f"{value_column} Trend",
    )


def create_bar_chart(
    df: pd.DataFrame,
    category_column: str,
    value_column: str,
):
    temp = df[[category_column, value_column]].copy()
    temp[value_column] = pd.to_numeric(
        temp[value_column],
        errors="coerce",
    )
    temp = temp.dropna()

    temp = (
        temp.groupby(category_column, as_index=False)[value_column]
        .sum()
        .sort_values(value_column, ascending=False)
    )

    return px.bar(
        temp,
        x=category_column,
        y=value_column,
        title=f"{value_column} by {category_column}",
    )


def create_distribution_chart(
    df: pd.DataFrame,
    value_column: str,
):
    temp = pd.to_numeric(
        df[value_column],
        errors="coerce",
    ).dropna()

    return px.histogram(
        temp,
        x=value_column,
        nbins=20,
        title=f"{value_column} Distribution",
    )


def create_scatter_chart(
    df: pd.DataFrame,
    x_column: str,
    y_column: str,
):
    temp = df[[x_column, y_column]].copy()

    temp[x_column] = pd.to_numeric(
        temp[x_column],
        errors="coerce",
    )
    temp[y_column] = pd.to_numeric(
        temp[y_column],
        errors="coerce",
    )
    temp = temp.dropna()

    return px.scatter(
        temp,
        x=x_column,
        y=y_column,
        trendline="ols",
        title=f"{y_column} vs {x_column}",
    )


def create_correlation_heatmap(df: pd.DataFrame):
    columns = numeric_columns(df)

    if len(columns) < 2:
        return None

    corr = df[columns].corr()

    return px.imshow(
        corr,
        text_auto=".2f",
        aspect="auto",
        title="Correlation Heatmap",
    )


def generate_recommended_charts(df: pd.DataFrame) -> list:
    charts = []

    dates = detect_date_columns(df)
    nums = numeric_columns(df)
    cats = categorical_columns(df)

    # 1. Trend charts: first detected date + up to 3 useful measures.
    if dates:
        date_column = dates[0]

        for value_column in nums[:3]:
            charts.append({
                "purpose": "trend",
                "selection": choose_chart(
                    df,
                    date_column,
                    value_column,
                ),
            })

    # 2. Category comparisons.
    if cats and nums:
        category_column = cats[0]

        for value_column in nums[:3]:
            charts.append({
                "purpose": "category_comparison",
                "selection": choose_chart(
                    df,
                    category_column,
                    value_column,
                ),
            })

    # 3. Distributions.
    for value_column in nums[:3]:
        charts.append({
            "purpose": "distribution",
            "selection": {
                "chart_type": "histogram",
                "reason": "A numeric distribution is best explored with a histogram.",
                "x": value_column,
                "y": None,
            },
        })

    # 4. Relationship chart.
    if len(nums) >= 2:
        charts.append({
            "purpose": "relationship",
            "selection": choose_chart(
                df,
                nums[0],
                nums[1],
            ),
        })

    # 5. Correlation matrix.
    if len(nums) >= 2:
        charts.append({
            "purpose": "correlation",
            "selection": {
                "chart_type": "heatmap",
                "reason": "Multiple numeric variables can be compared through a correlation matrix.",
                "x": None,
                "y": None,
            },
        })

    return charts


def create_chart(
    df: pd.DataFrame,
    chart_spec: dict,
):
    chart_type = chart_spec["chart_type"]
    x = chart_spec.get("x")
    y = chart_spec.get("y")

    if chart_type == "line":
        return create_line_chart(df, x, y)

    if chart_type == "bar":
        if y is None:
            counts = df[x].value_counts().reset_index()
            counts.columns = [x, "count"]
            return px.bar(
                counts,
                x=x,
                y="count",
                title=f"{x} Distribution",
            )

        return create_bar_chart(df, x, y)

    if chart_type == "scatter":
        return create_scatter_chart(df, x, y)

    if chart_type == "histogram":
        return create_distribution_chart(df, x)

    if chart_type == "heatmap":
        return create_correlation_heatmap(df)

    return None


def build_visualization_plan(df: pd.DataFrame) -> dict:
    return {
        "dataset": {
            "rows": len(df),
            "columns": len(df.columns),
            "date_columns": detect_date_columns(df),
            "numeric_columns": numeric_columns(df),
            "categorical_columns": categorical_columns(df),
            "identifier_columns": detect_identifier_columns(df),
        },
        "recommended_charts": generate_recommended_charts(df),
    }
