from __future__ import annotations

from typing import Any
import pandas as pd

from app.planner.analysis_planner import detect_date_columns, get_categorical_columns, infer_measure_roles


def _first(values):
    return values[0] if values else None


def _metric_column(df: pd.DataFrame, question: str) -> str | None:
    q = question.lower()
    roles = infer_measure_roles(df)
    for role in ("revenue", "profit", "cost", "discount", "quantity"):
        if role in q and roles.get(role):
            return roles[role][0]
    return _first(roles.get("revenue")) or _first(roles.get("profit")) or _first(roles.get("cost"))


def _period_table(df: pd.DataFrame, date_col: str, metric: str) -> pd.DataFrame:
    work = df[[date_col, metric]].copy()
    work[date_col] = pd.to_datetime(work[date_col], errors="coerce", format="mixed")
    work[metric] = pd.to_numeric(work[metric], errors="coerce")
    work = work.dropna(subset=[date_col, metric]).sort_values(date_col)
    if work.empty:
        return pd.DataFrame()
    monthly = work.set_index(date_col)[metric].resample("ME").sum().reset_index()
    return monthly


def _contributions(df: pd.DataFrame, dimension: str, date_col: str, metric: str) -> list[dict[str, Any]]:
    work = df[[dimension, date_col, metric]].copy()
    work[date_col] = pd.to_datetime(work[date_col], errors="coerce", format="mixed")
    work[metric] = pd.to_numeric(work[metric], errors="coerce")
    work = work.dropna(subset=[date_col, metric, dimension]).sort_values(date_col)
    if work.empty:
        return []
    periods = work[date_col].dt.to_period("M")
    work = work.assign(_period=periods)
    p = sorted(work["_period"].unique())
    if len(p) < 2:
        return []
    first, last = p[0], p[-1]
    grouped = work.groupby(["_period", dimension], dropna=False)[metric].sum().reset_index()
    a = grouped[grouped["_period"] == first].set_index(dimension)[metric]
    b = grouped[grouped["_period"] == last].set_index(dimension)[metric]
    joined = pd.concat([a.rename("first"), b.rename("last")], axis=1).fillna(0)
    joined["delta"] = joined["last"] - joined["first"]
    total_delta = float(joined["delta"].sum())
    joined["contribution_pct"] = (joined["delta"] / abs(total_delta) * 100) if total_delta else 0.0
    joined = joined.sort_values("delta", ascending=False)
    rows = []
    for idx, row in joined.head(8).iterrows():
        rows.append({
            "segment": str(idx),
            "first_value": float(row["first"]),
            "last_value": float(row["last"]),
            "delta": float(row["delta"]),
            "contribution_percent": float(row["contribution_pct"]),
        })
    return rows


def investigate_change(df: pd.DataFrame, question: str) -> dict[str, Any]:
    """Investigate an observed metric change without claiming causal attribution."""
    dates = detect_date_columns(df)
    metric = _metric_column(df, question)
    if not dates or not metric:
        raise ValueError("I need a date/time field and a business metric to investigate a change.")
    date_col = dates[0]
    monthly = _period_table(df, date_col, metric)
    if len(monthly) < 2:
        raise ValueError("At least two time periods are required for change investigation.")

    first = float(monthly.iloc[0][metric])
    last = float(monthly.iloc[-1][metric])
    delta = last - first
    pct = (delta / abs(first) * 100) if first else None
    direction = "increased" if delta > 0 else "decreased" if delta < 0 else "remained stable"

    candidates = []
    for dim in get_categorical_columns(df):
        if dim == date_col:
            continue
        contrib = _contributions(df, dim, date_col, metric)
        if contrib:
            positive = [x for x in contrib if x["delta"] > 0]
            negative = [x for x in contrib if x["delta"] < 0]
            strongest = (max(positive, key=lambda x: x["delta"]) if delta >= 0 and positive
                         else min(negative, key=lambda x: x["delta"]) if negative
                         else contrib[0])
            candidates.append({
                "dimension": dim,
                "strongest_segment": strongest,
                "segments": contrib,
            })

    # Rank dimensions by absolute movement of their strongest segment.
    candidates.sort(key=lambda x: abs(float(x["strongest_segment"]["delta"])), reverse=True)
    drivers = candidates[:5]

    answer = f"{metric} {direction} from {first:,.2f} in the first available period to {last:,.2f} in the latest period"
    if pct is not None:
        answer += f" ({abs(pct):.2f}% change)."
    else:
        answer += "."

    if drivers:
        top = drivers[0]["strongest_segment"]
        answer += f" The strongest observed segment movement is {top['segment']} within {drivers[0]['dimension']}, with a change of {top['delta']:,.2f}."
        answer += " These are contributing patterns in the observed data, not proven causal drivers."
    else:
        answer += " No categorical segment had enough data to identify a stronger observed contribution."

    return {
        "intent": "root_cause_investigation",
        "answer": answer,
        "grounded": True,
        "note": "Investigation ranks observed time and segment contributions; contribution is not proof of causation.",
        "evidence": {
            "metric": metric,
            "date_column": date_col,
            "first_period": str(monthly.iloc[0][date_col]),
            "last_period": str(monthly.iloc[-1][date_col]),
            "first_value": first,
            "last_value": last,
            "delta": delta,
            "percent_change": pct,
            "drivers": drivers,
        },
    }
