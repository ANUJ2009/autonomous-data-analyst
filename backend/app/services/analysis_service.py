from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

import pandas as pd

from app.insights.insight_engine import generate_insight_report
from app.llm.llm_adapter import LLMConfig, generate_llm_report
from app.orchestrator.orchestrator import run_autonomous_analysis
from app.profiling.profiler import profile_dataset
from app.planner.analysis_planner import infer_measure_roles, detect_identifier_columns
from app.quality.quality_checker import generate_quality_report
from app.cleaning.cleaning_engine import build_cleaning_report
from app.semantic.semantic_engine import infer_business_semantics
from app.anomaly import detect_anomalies
from app.business_health import calculate_business_health, build_executive_summary
from app.alerts import build_alerts
from app.history.comparison import build_run_comparison
from app.registry.registry import AnalysisRegistry
from app.versioning import DatasetVersionRegistry, compare_dataframes
from app.provenance.lineage import build_run_provenance, save_run_provenance


def _first_role(roles: dict, key: str):
    values = roles.get(key) or []
    return values[0] if values else None


def calculate_kpis(df: pd.DataFrame, roles: dict) -> dict:
    revenue_col = _first_role(roles, "revenue")
    cost_col = _first_role(roles, "cost")
    profit_col = _first_role(roles, "profit")
    quantity_col = _first_role(roles, "quantity")
    identifiers = detect_identifier_columns(df)

    def total(col):
        if not col or col not in df.columns:
            return None
        return float(pd.to_numeric(df[col], errors="coerce").fillna(0).sum())

    revenue = total(revenue_col)
    cost = total(cost_col)
    explicit_profit = total(profit_col)
    profit = explicit_profit
    profit_source = "profit column" if explicit_profit is not None else None

    if profit is None and revenue is not None and cost is not None:
        profit = revenue - cost
        profit_source = "revenue - cost"

    if "order_id" in df.columns:
        orders = int(df["order_id"].nunique(dropna=True))
        orders_source = "distinct order_id"
    elif identifiers:
        orders = int(df[identifiers[0]].nunique(dropna=True))
        orders_source = f"distinct {identifiers[0]}"
    else:
        orders = int(len(df))
        orders_source = "rows"

    margin = (profit / revenue * 100) if revenue not in (None, 0) and profit is not None else None
    quantity = total(quantity_col)

    return {
        "revenue": revenue,
        "profit": profit,
        "orders": orders,
        "margin_percent": margin,
        "cost": cost,
        "quantity": quantity,
        "sources": {
            "revenue": revenue_col,
            "cost": cost_col,
            "profit": profit_source,
            "orders": orders_source,
            "quantity": quantity_col,
        },
    }


def _relative_chart_url(chart_path: str, run_id: str) -> str | None:
    if not chart_path:
        return None
    path = Path(chart_path)
    marker = Path("output") / "runs" / run_id
    parts = path.parts
    try:
        idx = parts.index("output")
        rel = Path(*parts[idx:]).as_posix()
        return "/outputs/" + rel[len("output/"):]
    except ValueError:
        return "/outputs/" + str(Path("runs") / run_id / path.name).replace("\\", "/")


def _chart_items(evidence_package: dict, run_id: str) -> list[dict]:
    charts = []
    for item in evidence_package.get("execution_results", []):
        evidence = item.get("evidence", {})
        chart_path = evidence.get("chart_path")
        if not chart_path:
            continue
        spec = evidence.get("chart_spec", {})
        charts.append({
            "task_id": item.get("task_id"),
            "title": item.get("question", "Analysis chart"),
            "chart_type": spec.get("chart_type", "chart"),
            "url": _relative_chart_url(chart_path, run_id),
        })
    return charts


def run_full_analysis(
    df: pd.DataFrame,
    run_id: str | None = None,
    filename: str | None = None,
    source_ids: list[str] | None = None,
    provenance_origin: str = "uploaded_file",
    provenance_transformations: list[dict] | None = None,
    provenance_fusion: dict | None = None,
) -> dict:
    run_id = run_id or uuid4().hex[:10]
    output_root = Path("output") / "runs" / run_id
    output_root.mkdir(parents=True, exist_ok=True)
    # Step 43: create an auditable provenance record before analysis mutates any artifacts.
    provenance = build_run_provenance(
        df, run_id, filename=filename, source_ids=source_ids, origin=provenance_origin,
        transformations=provenance_transformations, fusion=provenance_fusion,
    )
    save_run_provenance(output_root, provenance)
    # Persist a run-scoped copy so follow-up natural-language questions can
    # be answered without asking the user to upload the dataset again.
    df.to_csv(output_root / "dataset.csv", index=False)

    profile = profile_dataset(df)
    quality = generate_quality_report(df)
    evidence = run_autonomous_analysis(df, output_dir=str(output_root))
    deterministic = generate_insight_report(evidence)

    llm_config = LLMConfig(
        provider=os.getenv("LLM_PROVIDER", "mock"),
        model=os.getenv("LLM_MODEL", "gpt-5.6-luna"),
        temperature=float(os.getenv("LLM_TEMPERATURE", "0.2")),
    )
    llm_report = generate_llm_report(deterministic, llm_config)

    roles = infer_measure_roles(df)
    semantics = infer_business_semantics(df)
    anomalies = detect_anomalies(df)
    kpis = calculate_kpis(df, roles)
    business_health = calculate_business_health(kpis, quality, anomalies, deterministic.get("key_insights", []))
    executive_summary = build_executive_summary(business_health, kpis, anomalies, deterministic.get("key_insights", []))
    alerts = build_alerts(business_health, anomalies, quality)

    result = {
        "run_id": run_id,
        "status": "completed",
        "dataset": {
            "filename": filename,
            "rows": len(df),
            "columns": len(df.columns),
            "column_names": list(df.columns),
        },
        "provenance": provenance,
        "kpis": kpis,
        "profile": profile,
        "quality": quality,
        "cleaning": build_cleaning_report(df),
        "plan_summary": evidence.get("plan_summary", {}),
        "planning_mode": evidence.get("planning_mode", "semantic_driven"),
        "business_focus": evidence.get("business_focus", {}),
        "semantic_plan_tasks": [
            {k: item.get(k) for k in ("question", "priority", "semantic_reason", "tool", "task", "variables")}
            for item in evidence.get("execution_results", [])
        ],
        "semantic_roles": evidence.get("semantic_roles", roles),
        "semantic_intelligence": semantics,
        "anomalies": anomalies,
        "business_health": business_health,
        "executive_summary": executive_summary,
        "alerts": alerts,
        "key_insights": deterministic.get("key_insights", []),
        "recommendations": deterministic.get("recommendations", []),
        "charts": _chart_items(evidence, run_id),
        "llm": {
            "provider": llm_report.get("provider"),
            "model": llm_report.get("model"),
            "grounded": llm_report.get("grounded", True),
            "narrative": llm_report.get("narrative", {}),
        },
        "evidence_summary": evidence.get("plan_summary", {}),
    }
    # Persist the complete result so report/export endpoints can serve the
    # same evidence-backed analysis without rerunning the pipeline.
    result["historical_comparison"] = {"available": False, "message": "This is the first completed run."}
    (output_root / "analysis_result.json").write_text(
        __import__("json").dumps(result, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    try:
        result["historical_comparison"] = build_run_comparison(run_id)
    except Exception:
        result["historical_comparison"] = {"available": False, "message": "Historical comparison unavailable."}
    (output_root / "analysis_result.json").write_text(
        __import__("json").dumps(result, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    # Persist dataset/run metadata independently of JSON artifacts.
    registry = AnalysisRegistry()
    dataset_record = registry.register_dataset(df, filename=filename)
    result["dataset"]["dataset_id"] = dataset_record["dataset_id"]

    # Step 24: persist dataset lineage/version and compare this snapshot with
    # the latest earlier snapshot having the same filename + schema.
    version_registry = DatasetVersionRegistry()
    version_info = version_registry.register(
        df, run_id=run_id, filename=filename, dataset_id=dataset_record["dataset_id"]
    )
    previous_version = version_info.get("previous_version")
    previous_df = None
    if previous_version:
        previous_path = Path("output") / "runs" / previous_version["run_id"] / "dataset.csv"
        if previous_path.exists():
            try:
                previous_df = pd.read_csv(previous_path)
            except Exception:
                previous_df = None
    result["dataset_version"] = {
        "lineage_id": version_info["lineage_id"],
        "version_id": version_info["version_id"],
        "version_number": version_info["version_number"],
        "previous_run_id": previous_version["run_id"] if previous_version else None,
        "change_detection": compare_dataframes(df, previous_df),
    }

    registry.register_run(result, dataset_record["dataset_id"])
    (output_root / "analysis_result.json").write_text(
        __import__("json").dumps(result, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    return result
