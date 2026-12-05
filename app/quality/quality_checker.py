import pandas as pd
import numpy as np


def check_missing_values(df: pd.DataFrame) -> dict:
    result = {}

    for column in df.columns:
        missing = int(df[column].isna().sum())
        percentage = round((missing / len(df)) * 100, 2) if len(df) else 0

        result[column] = {
            "missing_count": missing,
            "missing_percentage": percentage,
        }

    return result


def check_duplicate_rows(df: pd.DataFrame) -> dict:
    duplicate_count = int(df.duplicated().sum())
    percentage = round((duplicate_count / len(df)) * 100, 2) if len(df) else 0

    return {
        "duplicate_rows": duplicate_count,
        "percentage": percentage,
    }


def check_unique_values(df: pd.DataFrame) -> dict:
    result = {}

    for column in df.columns:
        result[column] = {
            "unique_values": int(df[column].nunique(dropna=True)),
            "total_values": len(df),
        }

    return result


def detect_outliers(df: pd.DataFrame) -> dict:
    result = {}

    numeric_columns = df.select_dtypes(include=np.number).columns

    for column in numeric_columns:
        series = df[column].dropna()

        if series.empty:
            result[column] = {
                "outlier_count": 0,
                "outlier_percentage": 0.0,
                "method": "IQR",
            }
            continue

        q1 = series.quantile(0.25)
        q3 = series.quantile(0.75)
        iqr = q3 - q1

        if iqr == 0:
            outlier_mask = pd.Series(False, index=series.index)
        else:
            lower = q1 - 1.5 * iqr
            upper = q3 + 1.5 * iqr
            outlier_mask = (series < lower) | (series > upper)

        count = int(outlier_mask.sum())

        result[column] = {
            "outlier_count": count,
            "outlier_percentage": round((count / len(series)) * 100, 2),
            "method": "IQR",
        }

    return result


def detect_category_inconsistencies(
    df: pd.DataFrame,
    min_unique: int = 2,
    max_unique: int = 50,
) -> dict:
    result = {}

    categorical_columns = df.select_dtypes(
        include=["object", "category"]
    ).columns

    for column in categorical_columns:
        values = (
            df[column]
            .dropna()
            .astype(str)
            .str.strip()
        )

        unique_values = values.unique()

        if not (min_unique <= len(unique_values) <= max_unique):
            continue

        normalized_groups = {}

        for value in unique_values:
            key = value.lower()
            normalized_groups.setdefault(key, []).append(value)

        inconsistent_groups = {
            key: sorted(set(group))
            for key, group in normalized_groups.items()
            if len(set(group)) > 1
        }

        result[column] = {
            "inconsistent_groups": inconsistent_groups,
            "inconsistency_count": len(inconsistent_groups),
        }

    return result


def detect_invalid_values(df: pd.DataFrame) -> dict:
    result = {}

    numeric_columns = df.select_dtypes(include=np.number).columns

    for column in numeric_columns:
        series = df[column]

        negative_count = int((series < 0).sum())

        result[column] = {
            "negative_values": negative_count,
        }

    return result


def calculate_quality_score(
    df: pd.DataFrame,
    missing_report: dict,
    duplicate_report: dict,
    outlier_report: dict,
    consistency_report: dict,
    invalid_report: dict,
) -> dict:

    score = 100.0

    total_cells = max(len(df) * max(len(df.columns), 1), 1)
    total_missing = sum(
        item["missing_count"]
        for item in missing_report.values()
    )

    missing_penalty = min(
        (total_missing / total_cells) * 100,
        25
    )

    duplicate_penalty = min(
        duplicate_report["percentage"] * 0.5,
        15
    )

    total_outliers = sum(
        item["outlier_count"]
        for item in outlier_report.values()
    )

    outlier_penalty = min(
        (total_outliers / max(len(df), 1)) * 100 * 0.5,
        15
    )

    consistency_issues = sum(
        item["inconsistency_count"]
        for item in consistency_report.values()
    )

    consistency_penalty = min(consistency_issues * 2, 15)

    invalid_values = sum(
        item["negative_values"]
        for item in invalid_report.values()
    )

    invalid_penalty = min(
        (invalid_values / max(len(df), 1)) * 100 * 0.5,
        15
    )

    score -= (
        missing_penalty
        + duplicate_penalty
        + outlier_penalty
        + consistency_penalty
        + invalid_penalty
    )

    score = max(0.0, min(100.0, round(score, 2)))

    if score >= 90:
        grade = "Excellent"
    elif score >= 75:
        grade = "Good"
    elif score >= 60:
        grade = "Needs Attention"
    else:
        grade = "Poor"

    return {
        "score": score,
        "grade": grade,
    }


def generate_quality_report(df: pd.DataFrame) -> dict:
    missing = check_missing_values(df)
    duplicates = check_duplicate_rows(df)
    unique = check_unique_values(df)
    outliers = detect_outliers(df)
    consistency = detect_category_inconsistencies(df)
    invalid = detect_invalid_values(df)

    quality_score = calculate_quality_score(
        df,
        missing,
        duplicates,
        outliers,
        consistency,
        invalid,
    )

    return {
        "missing_values": missing,
        "duplicate_rows": duplicates,
        "unique_values": unique,
        "outliers": outliers,
        "category_inconsistencies": consistency,
        "invalid_values": invalid,
        "quality_score": quality_score,
    }
