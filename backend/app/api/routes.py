from __future__ import annotations

import io
import json
from typing import Any
from pathlib import Path
from uuid import uuid4

import pandas as pd
from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from app.report_service import load_analysis, build_html_report, build_pdf_report

from app.question.memory import ConversationMemory
from app.services.analysis_service import run_full_analysis
from app.cleaning.cleaning_engine import build_cleaning_report, preview_cleaning, apply_safe_cleaning
from app.anomaly import detect_anomalies
from app.history.comparison import build_run_comparison, list_run_history
from app.registry.registry import AnalysisRegistry
from app.versioning import DatasetVersionRegistry
from app.refresh.refresh_service import refresh_dataset
from app.reliability.run_reliability import RunReliabilityService
from app.security.security import MAX_UPLOAD_BYTES, validate_filename, validate_run_id

router = APIRouter(prefix="/api", tags=["analysis"])


class AskRequest(BaseModel):
    run_id: str = Field(min_length=1, max_length=100)
    question: str = Field(min_length=2, max_length=500)


@router.get("/runs/latest")
def latest_run() -> dict:
    """Return the latest persisted completed analysis so the dashboard can resume after restart."""
    runs = AnalysisRegistry().list_runs(1)
    if not runs:
        raise HTTPException(status_code=404, detail="No persisted analysis run found.")
    run_id = runs[0].get("run_id")
    if not run_id:
        raise HTTPException(status_code=404, detail="Latest analysis run has no run id.")
    try:
        return load_analysis(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "autonomous-data-analyst"}


@router.get("/readiness")
def readiness() -> dict:
    from app.readiness import build_readiness_report
    return build_readiness_report()


def _read_upload(filename: str, content: bytes) -> pd.DataFrame:
    suffix = Path(filename).suffix.lower()
    try:
        if suffix == ".csv":
            return pd.read_csv(io.BytesIO(content))
        if suffix in {".xlsx", ".xls"}:
            return pd.read_excel(io.BytesIO(content))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read dataset: {exc}") from exc
    raise HTTPException(status_code=400, detail="Unsupported file type. Use CSV or Excel (.xlsx/.xls).")


@router.post("/analyze")
async def analyze_dataset(file: UploadFile = File(...)) -> dict:
    try:
        filename = validate_filename(file.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"Dataset exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.")
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    df = _read_upload(filename, content)
    if df.empty:
        raise HTTPException(status_code=400, detail="Dataset has no rows.")
    if len(df.columns) == 0:
        raise HTTPException(status_code=400, detail="Dataset has no columns.")
    run_id = uuid4().hex[:10]
    reliability = RunReliabilityService()
    reliability.begin(run_id, {"filename": filename, "rows": len(df), "columns": len(df.columns)})
    try:
        result = run_full_analysis(df, run_id=run_id, filename=filename)
        reliability.complete(run_id, {"filename": filename})
        return result
    except Exception as exc:
        reliability.fail(run_id, exc, {"filename": filename})
        raise HTTPException(status_code=500, detail=f"Analysis failed. Run {run_id} is recoverable if its snapshot was persisted: {exc}") from exc


@router.get('/reliability/runs')
def reliability_runs(limit: int = 100):
    svc = RunReliabilityService()
    return {'runs': svc.list(limit)}


@router.get('/reliability/recoverable')
def reliability_recoverable(limit: int = 100):
    svc = RunReliabilityService()
    return {'runs': svc.recoverable(limit)}


@router.get('/reliability/runs/{run_id}')
def reliability_run(run_id: str):
    try:
        validate_run_id(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        return RunReliabilityService().latest(run_id)
    except KeyError:
        raise HTTPException(status_code=404, detail='Reliability record not found.')


@router.post('/reliability/retry/{run_id}')
def reliability_retry(run_id: str):
    try:
        validate_run_id(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        return RunReliabilityService().retry(run_id)
    except KeyError:
        raise HTTPException(status_code=404, detail='Failed run not found.')
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f'Retry failed: {exc}') from exc




@router.post("/refresh")
async def refresh_dataset_endpoint(file: UploadFile = File(...), previous_run_id: str | None = None) -> dict:
    """Re-run the autonomous pipeline for a refreshed dataset and return change-focused metadata."""
    try:
        filename = validate_filename(file.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"Dataset exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.")
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    df = _read_upload(filename, content)
    if df.empty:
        raise HTTPException(status_code=400, detail="Dataset has no rows.")
    try:
        return refresh_dataset(df, filename, previous_run_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not refresh dataset: {exc}") from exc

@router.post("/clean-preview")
async def clean_preview(file: UploadFile = File(...)) -> dict:
    try:
        filename = validate_filename(file.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"Dataset exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.")
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    df = _read_upload(filename, content)
    if df.empty:
        raise HTTPException(status_code=400, detail="Dataset has no rows.")
    return {"filename": filename, **preview_cleaning(df)}


@router.post("/clean-download")
async def clean_download(file: UploadFile = File(...)):
    try:
        filename = validate_filename(file.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"Dataset exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.")
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    df = _read_upload(filename, content)
    cleaned, _ = apply_safe_cleaning(df)
    output_dir = Path("output") / "cleaning"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "cleaned_dataset.csv"
    cleaned.to_csv(output_path, index=False)
    return FileResponse(output_path, media_type="text/csv", filename="cleaned_dataset.csv")


@router.get("/anomalies/{run_id}")
def anomalies(run_id: str) -> dict:
    try:
        validate_run_id(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    run_dir = Path("output") / "runs" / run_id
    dataset_path = run_dir / "dataset.csv"
    if not dataset_path.exists():
        raise HTTPException(status_code=404, detail="Analysis run not found.")
    try:
        df = pd.read_csv(dataset_path)
        return {"run_id": run_id, **detect_anomalies(df)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not detect anomalies: {exc}") from exc


@router.get("/history/{run_id}")
def question_history(run_id: str) -> dict:
    try:
        validate_run_id(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    run_dir = Path("output") / "runs" / run_id
    dataset_path = run_dir / "dataset.csv"
    if not dataset_path.exists():
        raise HTTPException(status_code=404, detail="Analysis run not found.")
    history = ConversationMemory(run_dir).load()
    turns = []
    for item in history:
        result = item.get("result", {})
        turns.append({
            "question": item.get("question", ""),
            "answer": result.get("answer", ""),
            "intent": result.get("intent", "analysis"),
        })
    return {"run_id": run_id, "turns": turns, "count": len(turns)}


@router.post("/ask")
def ask_question(payload: AskRequest) -> dict:
    try:
        validate_run_id(payload.run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    run_dir = Path("output") / "runs" / payload.run_id
    dataset_path = run_dir / "dataset.csv"
    if not dataset_path.exists():
        raise HTTPException(status_code=404, detail="Analysis run not found. Upload and analyze a dataset first.")
    try:
        df = pd.read_csv(dataset_path)
        from app.gemini.hybrid_analyst import answer_hybrid_question
        result = answer_hybrid_question(df, payload.question, payload.run_id, run_dir)
        # Echo the exact run context used so the UI and operator can verify
        # that Ask Analyst did not silently switch to another dataset.
        result["dataset_context"] = {
            "run_id": payload.run_id,
            "filename": Path("output") / "runs" / payload.run_id / "dataset.csv",
            "rows": int(len(df)),
            "columns": int(len(df.columns)),
            "column_names": [str(c) for c in df.columns],
        }
        try:
            with (run_dir / "analysis_result.json").open("r", encoding="utf-8") as fh:
                stored = json.load(fh)
            result["dataset_context"]["filename"] = stored.get("dataset", {}).get("filename") or stored.get("filename") or "active dataset"
            source = stored.get("source")
            if source:
                result["dataset_context"]["source"] = source.get("source_name") or source.get("mode")
        except (OSError, json.JSONDecodeError, AttributeError):
            result["dataset_context"]["filename"] = "active dataset"
        return result
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not answer question: {exc}") from exc



@router.get("/business-health/{run_id}")
def business_health(run_id: str) -> dict:
    try:
        validate_run_id(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        data = load_analysis(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "run_id": run_id,
        "business_health": data.get("business_health", {}),
        "executive_summary": data.get("executive_summary", {}),
    }

@router.get("/alerts/{run_id}")
def alerts(run_id: str) -> dict:
    try:
        validate_run_id(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        data = load_analysis(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"run_id": run_id, "alerts": data.get("alerts", {})}



@router.get("/datasets")
def datasets(limit: int = 50) -> dict:
    limit = max(1, min(limit, 200))
    return {"datasets": AnalysisRegistry().list_datasets(limit)}


@router.get("/datasets/{dataset_id}")
def dataset_detail(dataset_id: str) -> dict:
    record = AnalysisRegistry().get_dataset(dataset_id)
    if not record:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    record["runs"] = AnalysisRegistry().list_runs(100, dataset_id=dataset_id)
    return record


@router.get("/registry/runs")
def registry_runs(limit: int = 50) -> dict:
    limit = max(1, min(limit, 200))
    return {"runs": AnalysisRegistry().list_runs(limit)}


@router.get("/registry/runs/{run_id}")
def registry_run_detail(run_id: str) -> dict:
    record = AnalysisRegistry().get_run(run_id)
    if not record:
        raise HTTPException(status_code=404, detail="Run not found in registry.")
    return record


@router.get("/history-runs")
def run_history(limit: int = 20) -> dict:
    limit = max(1, min(limit, 100))
    return {"runs": list_run_history(limit)}


@router.get("/compare/{run_id}")
def compare_run(run_id: str, previous_run_id: str | None = None) -> dict:
    try:
        validate_run_id(run_id)
        if previous_run_id:
            validate_run_id(previous_run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        return build_run_comparison(run_id, previous_run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not compare analysis runs: {exc}") from exc




@router.get("/versions/{run_id}")
def dataset_version(run_id: str) -> dict:
    """Return version/change metadata stored with an analysis run."""
    path = Path("output") / "runs" / run_id / "analysis_result.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Analysis run not found.")
    import json
    data = json.loads(path.read_text(encoding="utf-8"))
    return {"run_id": run_id, "dataset_version": data.get("dataset_version", {})}

@router.get("/provenance/{run_id}")
def provenance(run_id: str) -> dict:
    """Return the non-secret lineage/provenance record for an analysis run."""
    from app.provenance.lineage import load_run_provenance
    try:
        return load_run_provenance(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/report/{run_id}")
def report(run_id: str, format: str = "html"):
    try:
        data = load_analysis(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    fmt = format.lower()
    if fmt == "json":
        return JSONResponse(data)
    if fmt == "html":
        return HTMLResponse(build_html_report(data, run_id))
    if fmt == "pdf":
        path = Path("output") / "runs" / run_id / "reports" / "autonomous_data_analyst_report.pdf"
        build_pdf_report(data, run_id, path)
        return FileResponse(path, media_type="application/pdf", filename="autonomous_data_analyst_report.pdf")
    raise HTTPException(status_code=400, detail="Unsupported report format. Use html, pdf, or json.")


class ConnectorRequest(BaseModel):
    type: str = Field(min_length=1, max_length=30)
    path: str | None = Field(default=None, max_length=2000)
    url: str | None = Field(default=None, max_length=4000)
    format: str = Field(default="auto", max_length=20)
    records_key: str | None = Field(default=None, max_length=200)
    query: str | None = Field(default=None, max_length=10000)
    timeout_seconds: int = Field(default=20, ge=2, le=60)
    max_rows: int = Field(default=1000000, ge=1, le=1000000)
    dsn_env: str | None = Field(default=None, max_length=200)
    bucket: str | None = Field(default=None, max_length=200)
    key: str | None = Field(default=None, max_length=1000)
    region: str | None = Field(default=None, max_length=100)
    headers_env: dict[str, str] | None = None


@router.post("/connectors/test")
def test_connector(payload: ConnectorRequest):
    from app.connectors.connector_service import ConnectorService
    try:
        meta = ConnectorService.inspect(payload.model_dump())
        return {"status": "ok", **meta}
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Connector read failed: {exc}") from exc


@router.post("/connectors/analyze")
def analyze_connector(payload: ConnectorRequest):
    from app.connectors.connector_service import ConnectorService
    try:
        df, source_name = ConnectorService.load(payload.model_dump())
        if df.empty:
            raise ValueError("Connected dataset has no rows.")
        result = run_full_analysis(df, run_id=uuid4().hex[:10], filename=source_name)
        result["source"] = {"type": payload.type.lower(), "source_name": source_name, "mode": "connector"}
        return result
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Connector analysis failed: {exc}") from exc


class MonitorJobRequest(BaseModel):
    source_path: str = Field(min_length=1, max_length=1000)
    name: str | None = Field(default=None, max_length=200)
    approve_risky_join: bool = False
    interval_seconds: int = Field(default=300, ge=60, le=86400)


@router.post('/monitor/jobs')
def create_monitor_job(payload: MonitorJobRequest):
    from app.monitoring.monitor_service import MonitoringService
    try:
        return MonitoringService().create_job(payload.source_path, payload.name, payload.interval_seconds)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get('/monitor/jobs')
def monitor_jobs():
    from app.monitoring.monitor_service import MonitoringService
    return {'jobs': MonitoringService().list_jobs()}


@router.post('/monitor/jobs/{job_id}/enable')
def enable_monitor_job(job_id: str, enabled: bool = True):
    from app.monitoring.monitor_service import MonitoringService
    try:
        return MonitoringService().set_enabled(job_id, enabled)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail='Monitoring job not found.') from exc


@router.post('/monitor/jobs/{job_id}/check')
def check_monitor_job(job_id: str, force: bool = False):
    from app.monitoring.monitor_service import MonitoringService
    try:
        return MonitoringService().check_job(job_id, force=force)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail='Monitoring job not found.') from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get('/monitor/events')
def monitor_events(job_id: str | None = None, limit: int = 50):
    from app.monitoring.monitor_service import MonitoringService
    return {'events': MonitoringService().list_events(job_id, limit)}

# Step 28 — persistent source registry + connector-backed monitoring
class SourceCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    type: str = Field(min_length=1, max_length=30)
    path: str | None = Field(default=None, max_length=2000)
    url: str | None = Field(default=None, max_length=4000)
    format: str = Field(default="auto", max_length=20)
    records_key: str | None = Field(default=None, max_length=200)
    query: str | None = Field(default=None, max_length=10000)
    timeout_seconds: int = Field(default=20, ge=2, le=60)
    max_rows: int = Field(default=1000000, ge=1, le=1000000)
    dsn_env: str | None = Field(default=None, max_length=200)
    bucket: str | None = Field(default=None, max_length=200)
    key: str | None = Field(default=None, max_length=1000)
    region: str | None = Field(default=None, max_length=100)
    headers_env: dict[str, str] | None = None

class SourceMonitorRequest(BaseModel):
    source_id: str = Field(min_length=1, max_length=100)
    name: str | None = Field(default=None, max_length=200)
    interval_seconds: int = Field(default=300, ge=60, le=86400)

@router.post('/sources')
def create_source(payload: SourceCreateRequest):
    from app.registry.source_registry import SourceRegistry
    from app.connectors.connector_service import ConnectorService
    cfg = payload.model_dump(exclude_none=True)
    try:
        ConnectorService.load(cfg)
        return SourceRegistry().create(payload.name, cfg)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f'Source validation failed: {exc}') from exc

@router.get('/sources')
def sources(limit: int = 100):
    from app.registry.source_registry import SourceRegistry
    return {'sources': SourceRegistry().list(limit)}

@router.get('/sources/{source_id}')
def source_detail(source_id: str):
    from app.registry.source_registry import SourceRegistry
    item = SourceRegistry().get(source_id)
    if not item:
        raise HTTPException(status_code=404, detail='Source not found.')
    return item

@router.post('/sources/{source_id}/test')
def test_registered_source(source_id: str):
    from app.registry.source_registry import SourceRegistry
    from app.connectors.connector_service import ConnectorService
    reg = SourceRegistry(); item = reg.get(source_id)
    if not item:
        raise HTTPException(status_code=404, detail='Source not found.')
    try:
        df, source_name = ConnectorService.load(item['config'])
        reg.set_status(source_id, 'ok')
        return {'status': 'ok', 'source_id': source_id, 'source_name': source_name, 'rows': len(df), 'columns': len(df.columns)}
    except Exception as exc:
        reg.set_status(source_id, 'error')
        raise HTTPException(status_code=502, detail=f'Source test failed: {exc}') from exc

@router.post('/sources/{source_id}/analyze')
def analyze_registered_source(source_id: str):
    """Run the existing autonomous analysis pipeline against a registered connector."""
    from app.registry.source_registry import SourceRegistry
    from app.connectors.connector_service import ConnectorService
    reg = SourceRegistry()
    item = reg.get(source_id)
    if not item:
        raise HTTPException(status_code=404, detail='Source not found.')
    if not item.get('enabled', True):
        raise HTTPException(status_code=409, detail='Source is disabled. Enable it before analysis.')
    try:
        df, source_name = ConnectorService.load(item['config'])
        if df.empty:
            raise ValueError('Connected dataset has no rows.')
        run_id = uuid4().hex[:10]
        reliability = RunReliabilityService()
        reliability.begin(run_id, {"filename": source_name, "rows": len(df), "columns": len(df.columns), "source_id": source_id, "mode": "registered_connector"})
        try:
            result = run_full_analysis(df, run_id=run_id, filename=source_name)
            reliability.complete(run_id, {"filename": source_name, "source_id": source_id, "mode": "registered_connector"})
        except Exception as exc:
            reliability.fail(run_id, exc, {"filename": source_name, "source_id": source_id, "mode": "registered_connector"})
            raise
        result["source"] = {"source_id": source_id, "type": item.get('type'), "source_name": source_name, "mode": "registered_connector"}
        reg.set_status(source_id, 'ok')
        return result
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        reg.set_status(source_id, 'error')
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        reg.set_status(source_id, 'error')
        raise HTTPException(status_code=502, detail=f'Registered source analysis failed: {exc}') from exc


@router.post('/sources/{source_id}/enable')
def enable_source(source_id: str, enabled: bool = True):
    from app.registry.source_registry import SourceRegistry
    try:
        return SourceRegistry().set_enabled(source_id, enabled)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail='Source not found.') from exc

@router.post('/monitor/source-jobs')
def create_source_monitor_job(payload: SourceMonitorRequest):
    from app.monitoring.monitor_service import MonitoringService
    try:
        return MonitoringService().create_source_job(payload.source_id, payload.name, payload.interval_seconds)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

# Step 63 — multi-dataset workspace
@router.post("/fusion/workspace")
async def create_multi_dataset_workspace(files: list[UploadFile] = File(...)):
    """Build a multi-dataset workspace without blocking the FastAPI event loop."""
    import asyncio
    from app.fusion.multi_dataset_workspace import MultiDatasetWorkspace
    if len(files) < 2:
        raise HTTPException(status_code=400, detail="Upload at least two datasets for a multi-dataset workspace.")
    if len(files) > 8:
        raise HTTPException(status_code=400, detail="A workspace supports at most 8 datasets at a time.")
    payload = []
    for file in files:
        try:
            name = validate_filename(file.filename)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        content = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail=f"Dataset exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit: {name}")
        if not content:
            raise HTTPException(status_code=400, detail=f"Dataset is empty: {name}")
        payload.append((name, content))
    try:
        # Pandas/SQLite/relationship discovery are synchronous work. Run them off
        # the event loop so the UI remains responsive while the workspace is built.
        return await asyncio.wait_for(
            asyncio.to_thread(MultiDatasetWorkspace().register_files, payload),
            timeout=90,
        )
    except asyncio.TimeoutError as exc:
        raise HTTPException(status_code=504, detail="Workspace build timed out after 90 seconds. Try smaller files or build them separately.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Multi-dataset workspace failed: {exc}") from exc

# Step 29 — multi-source data fusion and join engine
class FusionProfileRequest(BaseModel):
    source_ids: list[str] = Field(min_length=2, max_length=8)

class FusionJoin(BaseModel):
    left_source_id: str = Field(min_length=1, max_length=100)
    right_source_id: str = Field(min_length=1, max_length=100)
    left_key: str = Field(min_length=1, max_length=200)
    right_key: str = Field(min_length=1, max_length=200)
    how: str = Field(default='left', max_length=20)

class FusionRequest(BaseModel):
    source_ids: list[str] = Field(min_length=2, max_length=8)
    joins: list[FusionJoin] = Field(min_length=1, max_length=7)
    name: str | None = Field(default=None, max_length=200)
    approve_risky_join: bool = False

@router.post('/fusion/profile')
def fusion_profile(payload: FusionProfileRequest):
    from app.fusion.fusion_service import FusionService
    try:
        return FusionService().profile(payload.source_ids)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f'Fusion profile failed: {exc}') from exc

@router.post('/fusion/preview')
def fusion_preview(payload: FusionRequest):
    from app.fusion.fusion_service import FusionService
    try:
        return FusionService().preview(payload.source_ids, [j.model_dump() for j in payload.joins])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f'Fusion preview failed: {exc}') from exc

@router.post('/fusion/analyze')
def fusion_analyze(payload: FusionRequest):
    from app.fusion.fusion_service import FusionService
    try:
        return FusionService().analyze(payload.source_ids, [j.model_dump() for j in payload.joins], payload.name, payload.approve_risky_join)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f'Fusion analysis failed: {exc}') from exc

@router.post('/fusion/integrity')
def fusion_integrity(payload: FusionRequest):
    from app.fusion.fusion_service import FusionService
    from app.fusion.integrity import FusionIntegrityEngine
    try:
        return FusionIntegrityEngine.assess(payload.source_ids, [j.model_dump() for j in payload.joins], FusionService())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f'Fusion integrity assessment failed: {exc}') from exc

# Step 30 — semantic relationship graph
class RelationshipGraphRequest(BaseModel):
    source_ids: list[str] | None = Field(default=None, max_length=8)

@router.post('/relationships/graph')
def relationship_graph(payload: RelationshipGraphRequest):
    from app.relationship.relationship_service import RelationshipService
    try:
        return RelationshipService().build_graph(payload.source_ids)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f'Relationship graph failed: {exc}') from exc


# Step 31 — autonomous entity model
class EntityModelRequest(BaseModel):
    source_ids: list[str] | None = Field(default=None, max_length=8)

@router.post("/entities/model")
def entity_model(payload: EntityModelRequest):
    from app.entity.entity_service import EntityModelService
    try:
        return EntityModelService().build_model(payload.source_ids)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Entity model failed: {exc}") from exc

# Step 32 — entity-aware question answering
class EntityAskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    source_ids: list[str] | None = Field(default=None, max_length=8)
    run_id: str | None = Field(default=None, max_length=100)

@router.post('/entity-ask')
def entity_ask(payload: EntityAskRequest):
    from app.entity.entity_qa import answer_entity_question
    try:
        output_root = Path('output') / 'runs' / payload.run_id if payload.run_id else Path('output') / 'runs'
        return answer_entity_question(payload.question, payload.source_ids, payload.run_id, output_root)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f'Entity question failed: {exc}') from exc

# Step 34 — autonomous analytical reasoning / planning
class AgentPlanRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    run_id: str | None = Field(default=None, max_length=100)

@router.post('/agent-plan')
def agent_plan(payload: AgentPlanRequest):
    from app.planner.agent_reasoning import build_reasoning_plan
    try:
        if payload.run_id:
            dataset_path = Path('output') / 'runs' / payload.run_id / 'dataset.csv'
            if not dataset_path.exists():
                raise HTTPException(status_code=404, detail='Analysis run not found.')
            df = pd.read_csv(dataset_path)
        else:
            df = pd.DataFrame()
        return {'question': payload.question, 'plan': build_reasoning_plan(payload.question, df)}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f'Agent planning failed: {exc}') from exc

# Step 33 — Natural-language analytics agent
class AgentAskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    run_id: str | None = Field(default=None, max_length=100)
    source_ids: list[str] | None = Field(default=None, max_length=8)

class AgentExecuteRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    run_id: str | None = Field(default=None, max_length=100)
    source_ids: list[str] | None = Field(default=None, max_length=8)

@router.post('/agent-confidence')
def agent_confidence(payload: AgentExecuteRequest) -> dict:
    """Return the confidence/uncertainty assessment for the current run and question."""
    from app.agent_nl import answer_agent_question
    from app.agent_confidence import assess_confidence
    try:
        run_dir = Path('output') / 'runs' / payload.run_id if payload.run_id else Path('output') / 'runs'
        if payload.run_id:
            dataset_path = run_dir / 'dataset.csv'
            if not dataset_path.exists():
                raise HTTPException(status_code=404, detail='Analysis run not found.')
            df = pd.read_csv(dataset_path)
        else:
            df = pd.DataFrame()
        result = answer_agent_question(df, payload.question, payload.run_id, run_dir, payload.source_ids, persist_memory=False)
        return {'question': payload.question, 'confidence': assess_confidence(result, df, payload.question)}
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f'Confidence assessment failed: {exc}') from exc

@router.get('/agent-memory/{run_id}')
def agent_memory(run_id: str) -> dict:
    from app.agent_memory import AgentMemory
    run_dir = Path('output') / 'runs' / run_id
    if not run_dir.exists():
        raise HTTPException(status_code=404, detail='Analysis run not found.')
    return {'run_id': run_id, 'turns': AgentMemory(run_dir).load(20)}

@router.post('/agent-execute')
def agent_execute(payload: AgentExecuteRequest):
    from app.agent_nl import execute_agent_plan
    try:
        run_dir = Path('output') / 'runs' / payload.run_id if payload.run_id else Path('output') / 'runs'
        if payload.run_id:
            dataset_path = run_dir / 'dataset.csv'
            if not dataset_path.exists():
                raise HTTPException(status_code=404, detail='Analysis run not found.')
            df = pd.read_csv(dataset_path)
        else:
            df = pd.DataFrame()
        result = execute_agent_plan(df=df, question=payload.question, run_id=payload.run_id, output_root=run_dir, source_ids=payload.source_ids)
        if payload.run_id:
            try:
                from app.provenance.lineage import load_run_provenance
                result["provenance"] = load_run_provenance(payload.run_id)
            except FileNotFoundError:
                pass
        return result
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f'Agent execution failed: {exc}') from exc

# Step 44 — autonomous cross-source reasoning
class CrossSourceAgentRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1200)
    run_id: str | None = Field(default=None, max_length=100)
    source_ids: list[str] | None = Field(default=None, max_length=8)

# Step 46 — one-click autonomous cross-source routing.
class AutonomousCrossSourceRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1200)
    run_id: str | None = Field(default=None, max_length=100)
    source_ids: list[str] | None = Field(default=None, max_length=8)

@router.post('/agent-cross-source-auto')
def agent_cross_source_auto(payload: AutonomousCrossSourceRequest):
    from app.planner.cross_source_autonomous import answer_autonomous_cross_source
    try:
        return answer_autonomous_cross_source(payload.question, payload.source_ids, payload.run_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f'Autonomous cross-source routing failed: {exc}') from exc

# Step 48 — unify cross-source evidence with the normal business-analysis context.
class UnifiedCrossSourceInsightRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1200)
    run_id: str | None = Field(default=None, max_length=100)
    source_ids: list[str] | None = Field(default=None, max_length=8)

@router.post('/agent-cross-source-insight')
def agent_cross_source_insight(payload: UnifiedCrossSourceInsightRequest):
    from app.cross_source_insights import build_unified_cross_source_insight
    try:
        return build_unified_cross_source_insight(payload.question, payload.source_ids, payload.run_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f'Unified cross-source insight failed: {exc}') from exc

@router.post('/agent-cross-source')
def agent_cross_source(payload: CrossSourceAgentRequest):
    from app.planner.cross_source_agent import answer_cross_source_question
    try:
        return answer_cross_source_question(payload.question, payload.source_ids, payload.run_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f'Cross-source agent failed: {exc}') from exc

# Step 45 — autonomous multi-source multi-step reasoning across relationship paths
class CrossSourceMultiStepRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1200)
    run_id: str | None = Field(default=None, max_length=100)
    source_ids: list[str] | None = Field(default=None, max_length=8)

@router.post('/agent-cross-source-multi')
def agent_cross_source_multi(payload: CrossSourceMultiStepRequest):
    from app.planner.cross_source_multi_step import answer_cross_source_multi_step
    try:
        return answer_cross_source_multi_step(payload.question, payload.source_ids, payload.run_id)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f'Cross-source multi-step agent failed: {exc}') from exc

@router.post('/agent-ask')
def agent_ask(payload: AgentAskRequest):
    from app.agent_nl import answer_agent_question
    try:
        run_dir = Path('output') / 'runs' / payload.run_id if payload.run_id else Path('output') / 'runs'
        if payload.run_id:
            dataset_path = run_dir / 'dataset.csv'
            if not dataset_path.exists():
                raise HTTPException(status_code=404, detail='Analysis run not found.')
            df = pd.read_csv(dataset_path)
        else:
            # Entity questions can load registered sources; non-entity questions require a run dataset.
            df = pd.DataFrame()
        result = answer_agent_question(df, payload.question, payload.run_id, run_dir, payload.source_ids)
        if payload.run_id:
            try:
                from app.provenance.lineage import load_run_provenance
                result["provenance"] = load_run_provenance(payload.run_id)
            except FileNotFoundError:
                pass
        return result
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f'Analytics agent failed: {exc}') from exc

# Step 39 — multi-step autonomous reasoning and evidence synthesis
class AgentMultiStepRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1200)
    run_id: str | None = Field(default=None, max_length=100)
    source_ids: list[str] | None = Field(default=None, max_length=8)

@router.post('/agent-multi-execute')
def agent_multi_execute(payload: AgentMultiStepRequest):
    from app.planner.multi_step_agent import execute_multi_step_agent
    try:
        run_dir = Path('output') / 'runs' / payload.run_id if payload.run_id else Path('output') / 'runs'
        if payload.run_id:
            dataset_path = run_dir / 'dataset.csv'
            if not dataset_path.exists():
                raise HTTPException(status_code=404, detail='Analysis run not found.')
            df = pd.read_csv(dataset_path)
        else:
            df = pd.DataFrame()
        result = execute_multi_step_agent(df=df, question=payload.question, run_id=payload.run_id, output_root=run_dir, source_ids=payload.source_ids)
        if payload.run_id:
            try:
                from app.provenance.lineage import load_run_provenance
                result["provenance"] = load_run_provenance(payload.run_id)
            except FileNotFoundError:
                pass
        return result
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f'Multi-step agent execution failed: {exc}') from exc

# Step 50 — persistent autonomous notification / incident center
@router.get('/notifications')
def notifications(status: str | None = None, job_id: str | None = None, limit: int = 50):
    from app.notifications import NotificationService
    return {'notifications': NotificationService().list(status=status, job_id=job_id, limit=limit)}

@router.get('/notifications/prioritized')
def prioritized_notifications(status: str | None = None, job_id: str | None = None, limit: int = 50):
    from app.notifications import NotificationService
    return {'notifications': NotificationService().prioritized(status=status, job_id=job_id, limit=limit)}

@router.post('/notifications/{notification_id}/acknowledge')
def acknowledge_notification(notification_id: str):
    from app.notifications import NotificationService
    try: return NotificationService().acknowledge(notification_id)
    except KeyError: raise HTTPException(status_code=404, detail='Notification not found.')

@router.post('/notifications/{notification_id}/resolve')
def resolve_notification(notification_id: str):
    from app.notifications import NotificationService
    try: return NotificationService().resolve(notification_id)
    except KeyError: raise HTTPException(status_code=404, detail='Notification not found.')

# Step 52 — correlate persistent notifications into incident-level work items.
@router.get('/incidents')
def incidents(status: str | None = None, job_id: str | None = None, limit: int = 50):
    try:
        from app.incidents.incident_service import IncidentService
        svc=IncidentService(); svc.sync()
        from app.incidents.lifecycle import IncidentLifecycleService
        IncidentLifecycleService().reconcile_all(limit=limit)
        from app.incidents.escalation import IncidentEscalationService
        IncidentEscalationService().evaluate(limit=limit)
        from app.incidents.incident_evidence import IncidentEvidenceService
        IncidentEvidenceService().enrich_all(limit=limit)
        return {'incidents': svc.list(status=status, job_id=job_id, limit=limit)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f'Incident correlation failed: {exc}') from exc

@router.get('/incidents/{incident_id}')
def incident_detail(incident_id: str):
    from app.incidents.incident_service import IncidentService
    svc=IncidentService(); svc.sync()
    from app.incidents.incident_evidence import IncidentEvidenceService
    IncidentEvidenceService().enrich(incident_id)
    item=svc.get(incident_id)
    if not item: raise HTTPException(status_code=404, detail='Incident not found.')
    item['notifications']=svc.notifications(incident_id); return item

@router.post('/incidents/{incident_id}/acknowledge')
def acknowledge_incident(incident_id: str):
    from app.incidents.incident_service import IncidentService
    try:return IncidentService().transition(incident_id,'acknowledged')
    except KeyError: raise HTTPException(status_code=404, detail='Incident not found.')

@router.post('/incidents/{incident_id}/resolve')
def resolve_incident(incident_id: str):
    from app.incidents.incident_service import IncidentService
    try:return IncidentService().transition(incident_id,'resolved')
    except KeyError: raise HTTPException(status_code=404, detail='Incident not found.')

@router.get('/incidents/{incident_id}/lifecycle')
def incident_lifecycle(incident_id: str, limit: int = 50):
    from app.incidents.lifecycle import IncidentLifecycleService
    svc = IncidentLifecycleService()
    if not svc.get(incident_id):
        raise HTTPException(status_code=404, detail='Incident not found.')
    return {'incident_id': incident_id, 'events': svc.history(incident_id, limit)}


@router.post('/incidents/lifecycle/reconcile')
def reconcile_incident_lifecycle(limit: int = 200):
    from app.incidents.lifecycle import IncidentLifecycleService
    return IncidentLifecycleService().reconcile_all(limit)



# Step 56 — evidence-backed response playbooks with explicit approval.
@router.post('/incidents/{incident_id}/response-plan')
def incident_response_plan(incident_id: str):
    try:
        from app.incidents.incident_service import IncidentService
        incident = IncidentService().get(incident_id)
        if not incident:
            raise HTTPException(status_code=404, detail='Incident not found.')
        from app.actions.response_service import ResponsePlaybookService
        return ResponsePlaybookService().create_plan(incident)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f'Response plan failed: {exc}') from exc

@router.get('/incidents/{incident_id}/response-plan')
def get_incident_response_plan(incident_id: str):
    from app.incidents.incident_service import IncidentService
    if not IncidentService().get(incident_id):
        raise HTTPException(status_code=404, detail='Incident not found.')
    from app.actions.response_service import ResponsePlaybookService
    return {'incident_id': incident_id, 'actions': ResponsePlaybookService().list(incident_id)}

@router.get('/response-actions')
def response_actions(incident_id: str | None = None, limit: int = 100):
    from app.actions.response_service import ResponsePlaybookService
    return {'actions': ResponsePlaybookService().list(incident_id, limit)}

@router.post('/response-actions/{action_id}/approve')
def approve_response_action(action_id: str):
    from app.actions.response_service import ResponsePlaybookService
    try:
        return ResponsePlaybookService().transition(
            action_id, 'approved', 'Explicit operator approval recorded.'
        )
    except KeyError:
        raise HTTPException(status_code=404, detail='Response action not found.')
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

@router.post('/response-actions/{action_id}/reject')
def reject_response_action(action_id: str):
    from app.actions.response_service import ResponsePlaybookService
    try:
        return ResponsePlaybookService().transition(
            action_id, 'rejected', 'Operator rejected the proposed response action.'
        )
    except KeyError:
        raise HTTPException(status_code=404, detail='Response action not found.')
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

@router.post('/response-actions/{action_id}/complete')
def complete_response_action(action_id: str):
    from app.actions.response_service import ResponsePlaybookService
    try:
        return ResponsePlaybookService().transition(
            action_id, 'completed', 'Operator marked the approved response action complete.'
        )
    except KeyError:
        raise HTTPException(status_code=404, detail='Response action not found.')
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

# Step 57 — approved response execution with internal-only side effects.
@router.post('/response-actions/{action_id}/execute')
def execute_response_action(action_id: str):
    from app.actions.execution_service import ResponseExecutionService
    try:
        return ResponseExecutionService().execute(action_id)
    except KeyError:
        raise HTTPException(status_code=404, detail='Response action not found.')
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f'Response execution failed: {exc}') from exc

@router.get('/response-actions/{action_id}/executions')
def response_action_executions(action_id: str, limit: int = 50):
    from app.actions.execution_service import ResponseExecutionService
    from app.actions.response_service import ResponsePlaybookService
    if not ResponsePlaybookService().get(action_id):
        raise HTTPException(status_code=404, detail='Response action not found.')
    return {'action_id': action_id, 'executions': ResponseExecutionService().list(action_id, limit)}

# Step 58 — post-execution operator outcome feedback.
@router.post('/response-actions/{action_id}/feedback')
def submit_response_feedback(action_id: str, payload: dict):
    from app.actions.feedback_service import ResponseFeedbackService
    try:
        return ResponseFeedbackService().submit(
            action_id,
            payload.get('outcome'),
            payload.get('operator', 'operator'),
            payload.get('rating'),
            payload.get('note', ''),
        )
    except KeyError:
        raise HTTPException(status_code=404, detail='Response action not found.')
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

@router.get('/response-actions/{action_id}/feedback')
def response_action_feedback(action_id: str, limit: int = 50):
    from app.actions.feedback_service import ResponseFeedbackService
    from app.actions.response_service import ResponsePlaybookService
    if not ResponsePlaybookService().get(action_id):
        raise HTTPException(status_code=404, detail='Response action not found.')
    return {'action_id': action_id, 'feedback': ResponseFeedbackService().list(action_id, limit)}

@router.get('/response-feedback/summary')
def response_feedback_summary(limit: int = 500):
    from app.actions.feedback_service import ResponseFeedbackService
    return ResponseFeedbackService().summary(limit)

@router.get('/response-learning/effectiveness')
def response_learning_effectiveness(limit: int = 500):
    from app.actions.feedback_service import ResponseFeedbackService
    return ResponseFeedbackService().effectiveness(limit)

@router.get('/response-actions/{action_id}/audit')
def response_action_audit(action_id: str, limit: int = 100):
    from app.actions.response_service import ResponsePlaybookService
    svc = ResponsePlaybookService()
    if not svc.get(action_id):
        raise HTTPException(status_code=404, detail='Response action not found.')
    return {'action_id': action_id, 'events': svc.audit(action_id, limit)}


# Step 60 — governed response-policy learning recommendations.
@router.post('/response-learning/policy-recommendations/generate')
def generate_response_policy_recommendations(limit: int = 500):
    from app.actions.policy_service import ResponsePolicyLearningService
    try:
        return ResponsePolicyLearningService().generate(limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f'Response policy learning failed: {exc}') from exc

@router.get('/response-learning/policy-recommendations')
def response_policy_recommendations(limit: int = 100):
    from app.actions.policy_service import ResponsePolicyLearningService
    return {'recommendations': ResponsePolicyLearningService().list(limit)}

@router.get('/response-learning/policy-summary')
def response_policy_summary(limit: int = 500):
    from app.actions.policy_service import ResponsePolicyLearningService
    return ResponsePolicyLearningService().summary(limit)

@router.post('/response-learning/policy-recommendations/{recommendation_id}/decision')
def decide_response_policy_recommendation(recommendation_id: str, payload: dict):
    from app.actions.policy_service import ResponsePolicyLearningService
    try:
        return ResponsePolicyLearningService().decide(
            recommendation_id,
            payload.get('decision'),
            payload.get('operator', 'operator'),
            payload.get('note', ''),
        )
    except KeyError:
        raise HTTPException(status_code=404, detail='Policy recommendation not found.')
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

@router.get('/incidents/{incident_id}/escalations')
def incident_escalations(incident_id: str, limit: int = 50):
    from app.incidents.incident_service import IncidentService
    if not IncidentService().get(incident_id):
        raise HTTPException(status_code=404, detail='Incident not found.')
    from app.incidents.escalation import IncidentEscalationService
    return {'incident_id': incident_id, 'escalations': IncidentEscalationService().list(incident_id, limit)}

@router.post('/incidents/escalation/evaluate')
def evaluate_incident_escalations(limit: int = 200):
    from app.incidents.escalation import IncidentEscalationService
    return IncidentEscalationService().evaluate(limit)

# Step 67 — governed fusion execution with explicit grain-safety approval.
class GovernedFusionRequest(BaseModel):
    source_ids: list[str] = Field(min_length=2, max_length=8)
    joins: list[dict[str, Any]] = Field(min_length=1, max_length=8)
    name: str | None = Field(default=None, max_length=200)
    approve_execution: bool = False
    acknowledge_grain_risk: bool = False
    approve_risky_join: bool = False

@router.post('/fusion/governed-execute')
def fusion_governed_execute(payload: GovernedFusionRequest):
    from app.fusion.governed_executor import GovernedFusionExecutor
    try:
        return GovernedFusionExecutor().execute(
            payload.source_ids,
            payload.joins,
            approve_execution=payload.approve_execution,
            acknowledge_grain_risk=payload.acknowledge_grain_risk,
            approve_risky_join=payload.approve_risky_join,
            name=payload.name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f'Governed fusion execution failed: {exc}') from exc


# Step 68 — post-fusion reconciliation and metric provenance validation.
class FusionPostValidationRequest(BaseModel):
    run_id: str = Field(min_length=1, max_length=100)

class FusionGovernanceAuditRequest(BaseModel):
    source_ids: list[str] = Field(min_length=2, max_length=8)
    joins: list[dict[str, Any]] = Field(min_length=1, max_length=8)
    integrity: dict[str, Any]
    aggregation_plan: dict[str, Any]
    run_id: str | None = Field(default=None, max_length=100)
    post_validation: dict[str, Any] | None = None

@router.post('/fusion/governance-audit')
def fusion_governance_audit(payload: FusionGovernanceAuditRequest):
    from app.fusion_audit.audit_service import FusionGovernanceAudit
    try:
        return FusionGovernanceAudit().build(
            source_ids=payload.source_ids,
            joins=payload.joins,
            integrity=payload.integrity,
            aggregation_plan=payload.aggregation_plan,
            run_id=payload.run_id,
            post_validation=payload.post_validation,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f'Fusion governance audit failed: {exc}') from exc

@router.post('/fusion/post-validate')
def fusion_post_validate(payload: FusionPostValidationRequest):
    from app.fusion.post_validation import FusionPostValidation
    try:
        return FusionPostValidation().validate(payload.run_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f'Fusion post-validation failed: {exc}') from exc

# Step 66 — safe pre-aggregation planning for risky fusion joins
class FusionAggregationPlanRequest(BaseModel):
    source_ids: list[str] = Field(min_length=2, max_length=8)
    joins: list[dict[str, Any]] = Field(min_length=1, max_length=8)

@router.post('/fusion/aggregation-plan')
def fusion_aggregation_plan(payload: FusionAggregationPlanRequest):
    from app.fusion.aggregation_planner import FusionAggregationPlanner
    from app.fusion.fusion_service import FusionService
    try:
        return FusionAggregationPlanner.plan(payload.source_ids, payload.joins, FusionService())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f'Fusion aggregation plan failed: {exc}') from exc
