import pandas as pd
import numpy as np


DATE_NAME_HINTS = (
    "date",
    "time",
    "timestamp",
    "created_at",
    "updated_at",
)


def detect_date_columns(df: pd.DataFrame) -> list:
    """Detect date columns using dtype, column-name hints, and parse success."""
    detected = []

    for column in df.columns:
        series = df[column]
        name = str(column).lower().strip()

        if pd.api.types.is_datetime64_any_dtype(series):
            detected.append(column)
            continue

        # Strong hint from the column name, e.g. order_date.
        name_hint = any(
            token in name
            for token in DATE_NAME_HINTS
        )

        if pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
            sample = series.dropna().astype(str).str.strip().head(100)

            if sample.empty:
                continue

            # format='mixed' handles strings robustly across pandas versions.
            parsed = pd.to_datetime(
                sample,
                errors="coerce",
                format="mixed",
            )

            success_rate = parsed.notna().mean()

            if success_rate >= 0.8 or (
                name_hint and success_rate >= 0.5
            ):
                detected.append(column)

    return detected


def convert_date_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with detected date columns converted to datetime."""
    result = df.copy()

    for column in detect_date_columns(result):
        result[column] = pd.to_datetime(
            result[column],
            errors="coerce",
            format="mixed",
        )

    return result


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


def get_numeric_analysis_columns(df: pd.DataFrame) -> list:
    numeric = list(df.select_dtypes(include=np.number).columns)
    identifiers = set(detect_identifier_columns(df))

    return [
        column
        for column in numeric
        if column not in identifiers
    ]


def descriptive_statistics(df: pd.DataFrame) -> dict:
    columns = get_numeric_analysis_columns(df)

    if not columns:
        return {}

    stats = df[columns].describe().T
    result = {}

    for column, row in stats.iterrows():
        result[column] = {
            "count": int(row["count"]),
            "mean": round(float(row["mean"]), 4),
            "std": (
                round(float(row["std"]), 4)
                if pd.notna(row["std"])
                else None
            ),
            "min": round(float(row["min"]), 4),
            "25%": round(float(row["25%"]), 4),
            "median": round(float(row["50%"]), 4),
            "75%": round(float(row["75%"]), 4),
            "max": round(float(row["max"]), 4),
        }

    return result


def categorical_summary(
    df: pd.DataFrame,
    top_n: int = 10,
) -> dict:
    result = {}

    categorical = df.select_dtypes(
        include=["object", "category", "bool"]
    )

    date_columns = set(detect_date_columns(df))

    for column in categorical.columns:
        if column in date_columns:
            continue

        counts = df[column].value_counts(
            dropna=False
        ).head(top_n)

        result[column] = {
            str(value): int(count)
            for value, count in counts.items()
        }

    return result


def correlation_analysis(df: pd.DataFrame) -> dict:
    columns = get_numeric_analysis_columns(df)

    if len(columns) < 2:
        return {}

    correlation = df[columns].corr()

    return {
        column: {
            other: round(float(value), 4)
            for other, value in correlation[column].items()
        }
        for column in correlation.columns
    }


def strongest_correlations(
    df: pd.DataFrame,
    top_n: int = 10,
) -> list:
    columns = get_numeric_analysis_columns(df)

    if len(columns) < 2:
        return []

    corr = df[columns].corr()
    pairs = []

    for i, column_a in enumerate(corr.columns):
        for j, column_b in enumerate(corr.columns):
            if j <= i:
                continue

            value = corr.loc[column_a, column_b]

            if pd.notna(value):
                numeric_value = float(value)

                pairs.append({
                    "column_a": column_a,
                    "column_b": column_b,
                    "correlation": round(numeric_value, 4),
                    "absolute_correlation": round(
                        abs(numeric_value),
                        4,
                    ),
                })

    pairs.sort(
        key=lambda item: item["absolute_correlation"],
        reverse=True,
    )

    return pairs[:top_n]


def group_analysis(
    df: pd.DataFrame,
    top_n: int = 10,
) -> dict:
    result = {}

    categorical = df.select_dtypes(
        include=["object", "category", "bool"]
    )

    date_columns = set(detect_date_columns(df))
    numeric_columns = get_numeric_analysis_columns(df)

    for category_column in categorical.columns:
        if category_column in date_columns:
            continue

        if df[category_column].nunique(
            dropna=True
        ) > 50:
            continue

        result[category_column] = {}

        for numeric_column in numeric_columns:
            grouped = (
                df.groupby(
                    category_column,
                    dropna=False,
                )[numeric_column]
                .agg(["count", "mean", "sum"])
                .sort_values("sum", ascending=False)
                .head(top_n)
            )

            result[category_column][numeric_column] = {
                str(index): {
                    "count": int(row["count"]),
                    "mean": round(float(row["mean"]), 4),
                    "sum": round(float(row["sum"]), 4),
                }
                for index, row in grouped.iterrows()
            }

    return result


def trend_analysis(df: pd.DataFrame) -> dict:
    result = {}
    working_df = convert_date_columns(df)
    dates = detect_date_columns(working_df)
    numeric_columns = get_numeric_analysis_columns(
        working_df
    )

    for date_column in dates:
        temp = working_df[
            [date_column] + numeric_columns
        ].copy()

        temp = temp.dropna(subset=[date_column])

        if temp.empty:
            continue

        temp["period"] = (
            temp[date_column]
            .dt.to_period("M")
            .astype(str)
        )

        result[date_column] = {}

        for numeric_column in numeric_columns:
            grouped = (
                temp.groupby("period")[numeric_column]
                .agg(["count", "sum", "mean"])
                .sort_index()
            )

            periods = list(grouped.index)

            values = {
                period: {
                    "count": int(row["count"]),
                    "sum": round(float(row["sum"]), 4),
                    "mean": round(float(row["mean"]), 4),
                }
                for period, row in grouped.iterrows()
            }

            growth = None

            if len(periods) >= 2:
                first = float(grouped.iloc[0]["sum"])
                last = float(grouped.iloc[-1]["sum"])

                if first != 0:
                    growth = round(
                        ((last - first) / abs(first)) * 100,
                        2,
                    )

            result[date_column][numeric_column] = {
                "periods": values,
                "overall_growth_percentage": growth,
            }

    return result


def generate_eda_findings(eda: dict) -> list:
    findings = []

    stats = eda["descriptive_statistics"]

    for column, values in stats.items():
        findings.append({
            "type": "descriptive",
            "message": (
                f"{column}: mean={values['mean']}, "
                f"median={values['median']}, "
                f"min={values['min']}, "
                f"max={values['max']}."
            ),
        })

    for date_column, columns in eda["trend_analysis"].items():
        for numeric_column, data in columns.items():
            growth = data["overall_growth_percentage"]

            if growth is None:
                continue

            if growth > 0:
                direction = "increased"
            elif growth < 0:
                direction = "decreased"
            else:
                direction = "remained unchanged"

            findings.append({
                "type": "trend",
                "message": (
                    f"{numeric_column} {direction} by "
                    f"{abs(growth):.2f}% across the available "
                    f"periods in {date_column}."
                ),
            })

    for pair in eda["strongest_correlations"][:5]:
        findings.append({
            "type": "correlation",
            "message": (
                f"{pair['column_a']} and "
                f"{pair['column_b']} have a correlation "
                f"of {pair['correlation']}."
            ),
        })

    return findings


def generate_eda_summary(df: pd.DataFrame) -> dict:
    date_columns = detect_date_columns(df)

    summary = {
        "dataset": {
            "rows": len(df),
            "columns": len(df.columns),
            "numeric_columns": get_numeric_analysis_columns(df),
            "identifier_columns": detect_identifier_columns(df),
            "categorical_columns": [
                column
                for column in df.select_dtypes(
                    include=["object", "category", "bool"]
                ).columns
                if column not in date_columns
            ],
            "date_columns": date_columns,
        },
        "descriptive_statistics": descriptive_statistics(df),
        "categorical_summary": categorical_summary(df),
        "correlations": correlation_analysis(df),
        "strongest_correlations": strongest_correlations(df),
        "group_analysis": group_analysis(df),
        "trend_analysis": trend_analysis(df),
    }

    summary["findings"] = generate_eda_findings(summary)

    return summary
