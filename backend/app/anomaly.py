
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from app.planner.analysis_planner import (
    detect_date_columns,
    get_categorical_columns,
    infer_measure_roles,
)


def _first(roles: dict, key: str) -> str | None:
    vals = roles.get(key) or []
    return vals[0] if vals else None


def _is_valid_metric(df: pd.DataFrame, column: str | None) -> bool:
    """Exclude missing and Boolean columns from numerical metrics."""

    if column is None or column not in df.columns:
        return False

    return not pd.api.types.is_bool_dtype(df[column])


def _severity(pct: float | None, direction: str = "") -> str:

    if pct is None:
        return "info"

    a = abs(pct)

    if a >= 40:
        return "critical"

    if a >= 20:
        return "warning"

    return "info"


def _temporal_anomalies(
    df: pd.DataFrame,
    date_col: str,
    metric: str
) -> list[dict[str, Any]]:

    # Prevent Boolean metrics from entering temporal calculations.
    if not _is_valid_metric(df, metric):
        return []

    if date_col not in df.columns:
        return []

    work = df[[date_col, metric]].copy()

    work[date_col] = pd.to_datetime(
        work[date_col],
        errors="coerce",
        format="mixed"
    )

    work[metric] = pd.to_numeric(
        work[metric],
        errors="coerce"
    )

    work[metric] = work[metric].replace(
        [np.inf, -np.inf],
        np.nan
    )

    work = work.dropna().sort_values(date_col)

    if work.empty:
        return []

    monthly = (
        work.set_index(date_col)[metric]
        .resample("ME")
        .sum()
        .dropna()
    )

    if len(monthly) < 3:
        return []

    changes = monthly.pct_change(fill_method=None) * 100

    # Prevent infinite percentage changes when previous value is zero.
    changes = changes.replace(
        [np.inf, -np.inf],
        np.nan
    )

    baseline = changes.dropna()

    if len(baseline) < 2:
        return []

    # Robust IQR threshold for historical percentage changes.
    q1, q3 = baseline.quantile([0.25, 0.75])

    iqr = q3 - q1

    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr

    alerts = []

    previous = monthly.shift(1)

    for period, value in baseline.items():

        if value < lower or value > upper:

            alerts.append({
                "type": "time_change",
                "severity": _severity(float(value)),
                "metric": metric,
                "period": str(period),
                "change_percent": float(value),
                "previous_value": float(previous.loc[period]),
                "value": float(monthly.loc[period]),
                "message": (
                    f"{metric} changed {value:+.1f}% in "
                    f"{period.strftime('%b %Y')}, "
                    "outside the historical change range."
                ),
                "method": (
                    "robust IQR on period-over-period "
                    "percentage changes"
                ),
            })

    return alerts


def _segment_anomalies(
    df: pd.DataFrame,
    metric: str,
    dimensions: list[str]
) -> list[dict[str, Any]]:

    # Boolean columns may be dimensions, but not numerical metrics.
    if not _is_valid_metric(df, metric):
        return []

    alerts = []

    work = df.copy()

    work[metric] = pd.to_numeric(
        work[metric],
        errors="coerce"
    )

    work[metric] = work[metric].replace(
        [np.inf, -np.inf],
        np.nan
    )

    for dim in dimensions:

        if dim not in work.columns:
            continue

        if dim == metric:
            continue

        grouped = (
            work.groupby(dim, dropna=False)[metric]
            .sum(min_count=1)
            .dropna()
        )

        grouped = grouped.replace(
            [np.inf, -np.inf],
            np.nan
        ).dropna()

        if len(grouped) < 4:
            continue

        q1, q3 = grouped.quantile([0.25, 0.75])

        iqr = q3 - q1

        if iqr == 0:
            continue

        low = q1 - 1.5 * iqr
        high = q3 + 1.5 * iqr

        for segment, value in grouped.items():

            if value < low or value > high:

                side = "high" if value > high else "low"

                alerts.append({
                    "type": "segment_outlier",
                    "severity": "warning",
                    "metric": metric,
                    "dimension": dim,
                    "segment": str(segment),
                    "value": float(value),
                    "direction": side,
                    "message": (
                        f"{dim} segment '{segment}' has unusually "
                        f"{side} {metric} ({value:,.2f}) "
                        "versus peer segments."
                    ),
                    "method": "1.5 IQR on segment totals",
                })

    return alerts


def _numeric_outliers(
    df: pd.DataFrame,
    metrics: list[str]
) -> list[dict[str, Any]]:

    alerts = []

    for col in metrics:

        # Skip missing and Boolean columns.
        if not _is_valid_metric(df, col):
            continue

        s = pd.to_numeric(
            df[col],
            errors="coerce"
        )

        # Additional protection after numeric conversion.
        if pd.api.types.is_bool_dtype(s):
            continue

        s = s.replace(
            [np.inf, -np.inf],
            np.nan
        ).dropna()

        if len(s) < 5:
            continue

        q1, q3 = s.quantile([0.25, 0.75])

        iqr = q3 - q1

        if iqr == 0:
            continue

        low = q1 - 1.5 * iqr
        high = q3 + 1.5 * iqr

        count = int(
            ((s < low) | (s > high)).sum()
        )

        if count:

            alerts.append({
                "type": "row_outlier",
                "severity": (
                    "warning"
                    if count < max(3, len(s) * 0.1)
                    else "critical"
                ),
                "metric": col,
                "outlier_count": count,
                "sample_size": int(len(s)),
                "lower_bound": float(low),
                "upper_bound": float(high),
                "message": (
                    f"{count} row(s) in {col} "
                    "fall outside the 1.5 IQR range."
                ),
                "method": "1.5 IQR",
            })

    return alerts


def detect_anomalies(df: pd.DataFrame) -> dict[str, Any]:

    """
    Detect unusual observations and changes.

    Boolean columns are excluded from numerical anomaly detection.
    Anomaly detection provides alerts, not causal diagnosis.
    """

    roles = infer_measure_roles(df)

    # Filter Boolean and unavailable columns from inferred roles.
    valid_roles = {
        role: [
            col for col in (columns or [])
            if _is_valid_metric(df, col)
        ]
        for role, columns in roles.items()
    }

    primary = (
        _first(valid_roles, "revenue")
        or _first(valid_roles, "profit")
        or _first(valid_roles, "cost")
        or _first(valid_roles, "quantity")
    )

    metrics = [
        x for x in (
            _first(valid_roles, "revenue"),
            _first(valid_roles, "profit"),
            _first(valid_roles, "cost"),
            _first(valid_roles, "discount"),
            _first(valid_roles, "quantity"),
        )
        if x
    ]

    # Avoid duplicate metric analysis.
    metrics = list(dict.fromkeys(metrics))

    dates = detect_date_columns(df)

    date_col = dates[0] if dates else None

    dimensions = get_categorical_columns(df)

    alerts: list[dict[str, Any]] = []

    # Temporal anomaly detection.
    if primary and date_col:

        alerts.extend(
            _temporal_anomalies(
                df,
                date_col,
                primary
            )
        )

    # Segment anomaly detection.
    if primary:

        alerts.extend(
            _segment_anomalies(
                df,
                primary,
                dimensions
            )
        )

    # Row-level numerical anomaly detection.
    alerts.extend(
        _numeric_outliers(df, metrics)
    )

    severity_order = {
        "critical": 0,
        "warning": 1,
        "info": 2
    }

    alerts.sort(
        key=lambda x: (
            severity_order.get(
                x.get("severity", "info"),
                9
            ),
            x.get("type", "")
        )
    )

    critical = sum(
        a.get("severity") == "critical"
        for a in alerts
    )

    warning = sum(
        a.get("severity") == "warning"
        for a in alerts
    )

    status = (
        "critical"
        if critical
        else "warning"
        if warning
        else "normal"
    )

    return {
        "status": status,

        "alert_count": len(alerts),

        "critical_count": critical,

        "warning_count": warning,

        "info_count": len(alerts) - critical - warning,

        "primary_metric": primary,

        "date_column": date_col,

        "alerts": alerts[:30],

        "methodology": [
            "Temporal anomalies use robust IQR thresholds on period-over-period percentage changes.",
            "Segment anomalies use 1.5 IQR on segment totals.",
            "Row-level numeric anomalies use the 1.5 IQR rule.",
            "Boolean columns are excluded from numerical anomaly detection.",
            "An anomaly is a signal for investigation, not proof of an error or cause.",
        ],
    }
