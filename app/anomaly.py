from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd

from app.planner.analysis_planner import detect_date_columns, get_categorical_columns, infer_measure_roles


def _first(roles: dict, key: str) -> str | None:
    vals = roles.get(key) or []
    return vals[0] if vals else None


def _severity(pct: float | None, direction: str = "") -> str:
    if pct is None:
        return "info"
    a = abs(pct)
    if a >= 40:
        return "critical"
    if a >= 20:
        return "warning"
    return "info"


def _temporal_anomalies(df: pd.DataFrame, date_col: str, metric: str) -> list[dict[str, Any]]:
    work = df[[date_col, metric]].copy()
    work[date_col] = pd.to_datetime(work[date_col], errors="coerce", format="mixed")
    work[metric] = pd.to_numeric(work[metric], errors="coerce")
    work = work.dropna().sort_values(date_col)
    if work.empty:
        return []
    monthly = work.set_index(date_col)[metric].resample("ME").sum().dropna()
    if len(monthly) < 3:
        return []
    changes = monthly.pct_change() * 100
    baseline = changes.dropna()
    # Robust change threshold: flag changes outside 1.5 IQR of historical pct changes.
    q1, q3 = baseline.quantile([0.25, 0.75])
    iqr = q3 - q1
    lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    alerts = []
    for period, value in changes.dropna().items():
        if value < lower or value > upper:
            alerts.append({
                "type": "time_change",
                "severity": _severity(float(value)),
                "metric": metric,
                "period": str(period),
                "change_percent": float(value),
                "previous_value": float(monthly.shift(1).loc[period]),
                "value": float(monthly.loc[period]),
                "message": f"{metric} changed {value:+.1f}% in {period.strftime('%b %Y')}, outside the historical change range.",
                "method": "robust IQR on period-over-period percentage changes",
            })
    return alerts


def _segment_anomalies(df: pd.DataFrame, metric: str, dimensions: list[str]) -> list[dict[str, Any]]:
    alerts = []
    work = df.copy()
    work[metric] = pd.to_numeric(work[metric], errors="coerce")
    for dim in dimensions:
        if dim not in work.columns:
            continue
        grouped = work.groupby(dim, dropna=False)[metric].sum().dropna()
        if len(grouped) < 4:
            continue
        q1, q3 = grouped.quantile([0.25, 0.75])
        iqr = q3 - q1
        if iqr == 0:
            continue
        low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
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
                    "message": f"{dim} segment '{segment}' has unusually {side} {metric} ({value:,.2f}) versus peer segments.",
                    "method": "1.5 IQR on segment totals",
                })
    return alerts


def _numeric_outliers(df: pd.DataFrame, metrics: list[str]) -> list[dict[str, Any]]:
    alerts = []
    for col in metrics:
        if col not in df.columns:
            continue
        s = pd.to_numeric(df[col], errors="coerce").dropna()
        if len(s) < 5:
            continue
        q1, q3 = s.quantile([0.25, 0.75])
        iqr = q3 - q1
        if iqr == 0:
            continue
        low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        count = int(((s < low) | (s > high)).sum())
        if count:
            alerts.append({
                "type": "row_outlier",
                "severity": "warning" if count < max(3, len(s) * 0.1) else "critical",
                "metric": col,
                "outlier_count": count,
                "sample_size": int(len(s)),
                "lower_bound": float(low),
                "upper_bound": float(high),
                "message": f"{count} row(s) in {col} fall outside the 1.5 IQR range.",
                "method": "1.5 IQR",
            })
    return alerts


def detect_anomalies(df: pd.DataFrame) -> dict[str, Any]:
    """Detect unusual observations and changes; this is alerting, not causal diagnosis."""
    roles = infer_measure_roles(df)
    primary = _first(roles, "revenue") or _first(roles, "profit") or _first(roles, "cost") or _first(roles, "quantity")
    metrics = [x for x in (_first(roles, "revenue"), _first(roles, "profit"), _first(roles, "cost"), _first(roles, "discount"), _first(roles, "quantity")) if x]
    dates = detect_date_columns(df)
    date_col = dates[0] if dates else None
    dimensions = get_categorical_columns(df)

    alerts: list[dict[str, Any]] = []
    if primary and date_col:
        alerts.extend(_temporal_anomalies(df, date_col, primary))
    if primary:
        alerts.extend(_segment_anomalies(df, primary, dimensions))
    alerts.extend(_numeric_outliers(df, metrics))

    severity_order = {"critical": 0, "warning": 1, "info": 2}
    alerts.sort(key=lambda x: (severity_order.get(x.get("severity", "info"), 9), x.get("type", "")))
    critical = sum(a.get("severity") == "critical" for a in alerts)
    warning = sum(a.get("severity") == "warning" for a in alerts)
    status = "critical" if critical else "warning" if warning else "normal"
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
            "An anomaly is a signal for investigation, not proof of an error or cause.",
        ],
    }
