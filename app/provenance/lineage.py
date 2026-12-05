from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from app.registry.source_registry import SourceRegistry


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _frame_hash(df: pd.DataFrame) -> str:
    # Hash the exact persisted tabular representation used by a run.
    csv = df.to_csv(index=False, lineterminator="\n").encode("utf-8")
    return _sha256_bytes(csv)


def _schema_hash(df: pd.DataFrame) -> str:
    schema = [{"column": str(c), "dtype": str(df[c].dtype)} for c in df.columns]
    return _sha256_bytes(json.dumps(schema, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def _source_metadata(source_ids: list[str] | None, db_path: str = "output/registry.db") -> list[dict[str, Any]]:
    if not source_ids:
        return []
    registry = SourceRegistry(db_path)
    items = []
    for source_id in source_ids:
        item = registry.get(source_id)
        if not item:
            items.append({"source_id": source_id, "status": "not_found"})
            continue
        config = item.get("config", {})
        # Never expose secrets; SourceRegistry already redacts env references.
        items.append({
            "source_id": item.get("source_id"),
            "name": item.get("name"),
            "type": item.get("type"),
            "enabled": item.get("enabled"),
            "last_status": item.get("last_status"),
            "config": {
                "type": config.get("type"),
                "path": config.get("path"),
                "url": config.get("url"),
                "format": config.get("format"),
                "records_key": config.get("records_key"),
                "query": config.get("query"),
                "headers_env": config.get("headers_env"),
            },
        })
    return items


def build_run_provenance(
    df: pd.DataFrame,
    run_id: str,
    filename: str | None = None,
    source_ids: list[str] | None = None,
    origin: str = "uploaded_file",
    transformations: list[dict[str, Any]] | None = None,
    fusion: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build an auditable, non-secret provenance record for an analysis run."""
    now = datetime.now(timezone.utc).isoformat()
    source_ids = list(dict.fromkeys(source_ids or []))
    sources = _source_metadata(source_ids)
    source_type = "registered_connector" if sources else origin
    lineage_id = "lin_" + _sha256_bytes((source_type + "|" + "|".join(source_ids) + "|" + str(filename or "")).encode())[:16]

    record: dict[str, Any] = {
        "lineage_id": lineage_id,
        "run_id": run_id,
        "created_at": now,
        "origin": source_type,
        "filename": filename,
        "dataset": {
            "rows": int(len(df)),
            "columns": int(len(df.columns)),
            "column_names": [str(c) for c in df.columns],
            "schema_fingerprint": _schema_hash(df),
            "content_fingerprint": _frame_hash(df),
        },
        "sources": sources,
        "source_ids": source_ids,
        "transformations": transformations or [],
        "fusion": fusion or None,
        "audit": {
            "secrets_stored": False,
            "reproducible_input_snapshot": True,
            "provenance_version": "1.0",
        },
    }
    return record


def save_run_provenance(run_dir: str | Path, provenance: dict[str, Any]) -> Path:
    path = Path(run_dir) / "provenance.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return path


def load_run_provenance(run_id: str, root: str | Path = "output/runs") -> dict[str, Any]:
    path = Path(root) / run_id / "provenance.json"
    if not path.exists():
        raise FileNotFoundError(f"Provenance not found for run: {run_id}")
    return json.loads(path.read_text(encoding="utf-8"))
