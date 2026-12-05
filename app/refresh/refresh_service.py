from __future__ import annotations

from pathlib import Path
from typing import Any
import json

from app.versioning import DatasetVersionRegistry
from app.history.comparison import build_run_comparison
from app.services.analysis_service import run_full_analysis


def refresh_dataset(df, filename: str, previous_run_id: str | None = None) -> dict[str, Any]:
    """Run a fresh analysis for a refreshed dataset and attach a change-focused summary."""
    run_id = __import__("uuid").uuid4().hex[:10]
    result = run_full_analysis(df, run_id=run_id, filename=filename)

    version = result.get("dataset_version", {})
    previous = previous_run_id
    if not previous and version.get("previous_version"):
        previous = version["previous_version"].get("run_id")

    comparison = None
    if previous:
        try:
            comparison = build_run_comparison(run_id, previous)
        except Exception:
            comparison = None

    result["refresh"] = {
        "mode": "incremental_refresh",
        "previous_run_id": previous,
        "current_run_id": run_id,
        "comparison_available": comparison is not None,
        "summary": _build_summary(comparison),
    }

    out = Path("output") / "runs" / run_id / "refresh_summary.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result["refresh"], indent=2, default=str), encoding="utf-8")
    return result


def _build_summary(comparison: dict[str, Any] | None) -> dict[str, Any]:
    if not comparison:
        return {"status": "baseline", "message": "No previous run was available; this refresh becomes the new baseline."}
    kpis = comparison.get("kpis", {})
    changed = []
    for name, item in kpis.items():
        if isinstance(item, dict) and abs(float(item.get("percent_change", 0) or 0)) > 0:
            changed.append({
                "metric": name,
                "percent_change": item.get("percent_change"),
                "absolute_change": item.get("absolute_change"),
            })
    changed.sort(key=lambda x: abs(float(x.get("percent_change") or 0)), reverse=True)
    return {
        "status": "changed" if changed else "unchanged",
        "changed_metrics": changed,
        "new_alerts": comparison.get("alerts", {}).get("new", []) if isinstance(comparison.get("alerts"), dict) else [],
        "resolved_alerts": comparison.get("alerts", {}).get("resolved", []) if isinstance(comparison.get("alerts"), dict) else [],
        "message": "Refresh completed and compared with the previous run.",
    }
