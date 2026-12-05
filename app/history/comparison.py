from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _runs_root() -> Path:
    return Path("output") / "runs"


def _load(run_id: str) -> dict[str, Any]:
    path = _runs_root() / run_id / "analysis_result.json"
    if not path.exists():
        raise FileNotFoundError(f"Analysis run not found: {run_id}")
    return json.loads(path.read_text(encoding="utf-8"))


def _number(value):
    return float(value) if isinstance(value, (int, float)) and value is not None else None


def _delta(current, previous):
    c, p = _number(current), _number(previous)
    if c is None or p is None:
        return None
    return c - p


def _pct_change(current, previous):
    c, p = _number(current), _number(previous)
    if c is None or p in (None, 0):
        return None
    return (c - p) / abs(p) * 100


def _kpi_comparison(current: dict, previous: dict) -> dict:
    out = {}
    labels = {
        "revenue": "Revenue",
        "profit": "Profit",
        "orders": "Orders",
        "margin_percent": "Margin",
        "cost": "Cost",
        "quantity": "Quantity",
    }
    for key, label in labels.items():
        c, p = current.get(key), previous.get(key)
        out[key] = {
            "label": label,
            "current": c,
            "previous": p,
            "delta": _delta(c, p),
            "percent_change": _pct_change(c, p),
        }
    return out


def _direction(value):
    if value is None or abs(value) < 1e-12:
        return "unchanged"
    return "up" if value > 0 else "down"


def _summary(kpis: dict, anomalies_current: dict, anomalies_previous: dict) -> list[str]:
    statements = []
    for key in ("revenue", "profit", "orders", "margin_percent", "cost"):
        item = kpis.get(key, {})
        pct = item.get("percent_change")
        if pct is None:
            continue
        label = item.get("label", key.title())
        direction = _direction(item.get("delta"))
        statements.append(f"{label} is {direction} {abs(pct):.1f}% versus the previous run.")
    ac = int(anomalies_current.get("summary", {}).get("alert_count", len(anomalies_current.get("alerts", []))) or 0)
    ap = int(anomalies_previous.get("summary", {}).get("alert_count", len(anomalies_previous.get("alerts", []))) or 0)
    if ac != ap:
        statements.append(f"Anomaly alerts changed from {ap} to {ac}.")
    if not statements:
        statements.append("No comparable KPI movement was available between these runs.")
    return statements[:6]


def build_run_comparison(current_run_id: str, previous_run_id: str | None = None) -> dict[str, Any]:
    current = _load(current_run_id)
    if previous_run_id:
        previous = _load(previous_run_id)
    else:
        previous = None
        for run in list_run_history(limit=100):
            if run["run_id"] != current_run_id:
                previous = _load(run["run_id"])
                break

    if previous is None:
        return {
            "available": False,
            "current_run_id": current_run_id,
            "previous_run_id": None,
            "message": "No previous completed analysis run is available yet.",
            "comparison": None,
        }

    kpis = _kpi_comparison(current.get("kpis", {}), previous.get("kpis", {}))
    current_anomalies = current.get("anomalies", {})
    previous_anomalies = previous.get("anomalies", {})
    current_alerts = current.get("alerts", {}).get("alerts", [])
    previous_alerts = previous.get("alerts", {}).get("alerts", [])
    current_alert_keys = {str(a.get("title") or a.get("message") or a) for a in current_alerts}
    previous_alert_keys = {str(a.get("title") or a.get("message") or a) for a in previous_alerts}

    return {
        "available": True,
        "current_run_id": current_run_id,
        "previous_run_id": previous.get("run_id"),
        "current_dataset": current.get("dataset", {}),
        "previous_dataset": previous.get("dataset", {}),
        "kpis": kpis,
        "anomaly_alerts": {
            "current": len(current_anomalies.get("alerts", [])),
            "previous": len(previous_anomalies.get("alerts", [])),
        },
        "business_health": {
            "current": current.get("business_health", {}).get("score"),
            "previous": previous.get("business_health", {}).get("score"),
            "delta": _delta(current.get("business_health", {}).get("score"), previous.get("business_health", {}).get("score")),
        },
        "alerts": {
            "current": len(current_alerts),
            "previous": len(previous_alerts),
            "new": sorted(current_alert_keys - previous_alert_keys),
            "resolved": sorted(previous_alert_keys - current_alert_keys),
        },
        "summary": _summary(kpis, current_anomalies, previous_anomalies),
    }


def list_run_history(limit: int = 20) -> list[dict[str, Any]]:
    root = _runs_root()
    if not root.exists():
        return []
    rows = []
    for path in root.iterdir():
        result_path = path / "analysis_result.json"
        if not path.is_dir() or not result_path.exists():
            continue
        try:
            data = json.loads(result_path.read_text(encoding="utf-8"))
            rows.append({
                "run_id": data.get("run_id", path.name),
                "filename": data.get("dataset", {}).get("filename"),
                "rows": data.get("dataset", {}).get("rows"),
                "revenue": data.get("kpis", {}).get("revenue"),
                "profit": data.get("kpis", {}).get("profit"),
                "margin_percent": data.get("kpis", {}).get("margin_percent"),
                "health_score": data.get("business_health", {}).get("score"),
                "created_at": result_path.stat().st_mtime,
            })
        except Exception:
            continue
    rows.sort(key=lambda x: x["created_at"], reverse=True)
    return rows[:limit]
