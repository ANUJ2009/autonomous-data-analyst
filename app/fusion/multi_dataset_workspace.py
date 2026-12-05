from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable

from app.connectors.connector_service import ConnectorService
from app.registry.source_registry import SourceRegistry
from app.relationship.relationship_service import RelationshipService


class MultiDatasetWorkspace:
    """Batch-register uploaded datasets and build an evidence-backed workspace.

    Files are copied into a managed local workspace so their source definitions
    remain reusable after the HTTP request ends. Relationship discovery is
    automatic, but joins are never executed without evidence-backed keys.
    """

    def __init__(self, db_path: str | Path = "output/registry.db", storage_dir: str | Path = "output/source_uploads"):
        self.db_path = Path(db_path)
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.registry = SourceRegistry(self.db_path)

    @staticmethod
    def _safe_filename(name: str) -> str:
        raw = Path(str(name or "dataset.csv")).name
        stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(raw).stem).strip("._") or "dataset"
        suffix = Path(raw).suffix.lower()
        if suffix not in {".csv", ".xlsx", ".xls"}:
            raise ValueError("Workspace supports CSV or Excel (.csv, .xlsx, .xls) files only.")
        return stem + suffix

    def register_files(self, files: Iterable[tuple[str, bytes]]) -> dict[str, Any]:
        items = list(files)
        if len(items) < 2:
            raise ValueError("Upload at least two datasets for a multi-dataset workspace.")
        if len(items) > 8:
            raise ValueError("A workspace supports at most 8 datasets at a time.")

        registered = []
        created_ids: list[str] = []
        for original_name, content in items:
            if not content:
                raise ValueError(f"Dataset is empty: {original_name}")
            filename = self._safe_filename(original_name)
            # SourceRegistry generates the stable ID. Validate the bytes first,
            # then write under a name that cannot escape the workspace directory.
            import io
            import pandas as pd
            suffix = Path(filename).suffix.lower()
            try:
                df = pd.read_csv(io.BytesIO(content)) if suffix == ".csv" else pd.read_excel(io.BytesIO(content))
            except Exception as exc:
                raise ValueError(f"Could not read dataset {original_name}: {exc}") from exc
            if df.empty or len(df.columns) == 0:
                raise ValueError(f"Dataset has no usable rows/columns: {original_name}")

            from uuid import uuid4
            stored = self.storage_dir / f"{uuid4().hex[:10]}_{filename}"
            stored.write_bytes(content)
            cfg = {"type": "file", "path": str(stored), "max_rows": 1_000_000}
            item = self.registry.create(Path(filename).stem, cfg)
            created_ids.append(item["source_id"])
            registered.append({
                "source_id": item["source_id"],
                "name": item["name"],
                "filename": filename,
                "rows": int(len(df)),
                "columns": int(len(df.columns)),
                "stored_path": str(stored),
            })

        try:
            graph = RelationshipService(self.db_path).build_graph(created_ids)
        except Exception:
            # Keep the registered sources auditable even if graph discovery fails.
            raise

        return {
            "workspace": {
                "datasets": registered,
                "dataset_count": len(registered),
                "relationship_count": len(graph.get("edges", [])),
                "strong_relationship_count": int(graph.get("summary", {}).get("strong_relationships", 0)),
                "guardrail": "Datasets are registered and relationships are discovered automatically; no join is executed until a supported relationship is selected.",
            },
            "relationship_graph": graph,
        }
