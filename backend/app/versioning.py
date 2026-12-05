from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any


def _norm_filename(filename: str | None) -> str:
    return Path(filename or "dataset.csv").name.strip().lower()


def _schema_signature(df) -> str:
    payload = "|".join(f"{c}:{str(df[c].dtype)}" for c in df.columns)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _fingerprint(df) -> str:
    return hashlib.sha256(df.to_csv(index=False).encode("utf-8")).hexdigest()


class DatasetVersionRegistry:
    """Persistent dataset lineage/version tracking on top of the Step 23 SQLite registry."""

    def __init__(self, db_path: str | Path = "output/registry.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._connect() as conn:
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS dataset_versions (
                version_id INTEGER PRIMARY KEY AUTOINCREMENT,
                lineage_id TEXT NOT NULL,
                dataset_id TEXT,
                run_id TEXT NOT NULL,
                filename TEXT,
                fingerprint TEXT NOT NULL,
                schema_signature TEXT NOT NULL,
                rows INTEGER NOT NULL,
                columns INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_versions_lineage ON dataset_versions(lineage_id, version_id DESC);
            CREATE INDEX IF NOT EXISTS idx_versions_run ON dataset_versions(run_id);
            """)

    @staticmethod
    def lineage_id(df, filename: str | None) -> str:
        payload = _norm_filename(filename) + "|" + "|".join(map(str, df.columns))
        return "lin_" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def register(self, df, run_id: str, filename: str | None = None, dataset_id: str | None = None) -> dict[str, Any]:
        lineage = self.lineage_id(df, filename)
        fingerprint = _fingerprint(df)
        schema = _schema_signature(df)
        with self._connect() as conn:
            previous = conn.execute(
                "SELECT * FROM dataset_versions WHERE lineage_id=? ORDER BY version_id DESC LIMIT 1",
                (lineage,),
            ).fetchone()
            version_number = (int(previous["version_id"]) + 1) if previous else 1
            conn.execute(
                """INSERT INTO dataset_versions(lineage_id,dataset_id,run_id,filename,fingerprint,schema_signature,rows,columns)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (lineage, dataset_id, run_id, filename, fingerprint, schema, len(df), len(df.columns)),
            )
            version_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        return {
            "lineage_id": lineage,
            "version_id": version_id,
            "version_number": version_number,
            "fingerprint": fingerprint,
            "schema_signature": schema,
            "previous_version": self._row(previous),
        }

    def get_latest_before(self, lineage_id: str, run_id: str | None = None):
        with self._connect() as conn:
            if run_id:
                row = conn.execute(
                    "SELECT * FROM dataset_versions WHERE lineage_id=? AND run_id<>? ORDER BY version_id DESC LIMIT 1",
                    (lineage_id, run_id),
                ).fetchone()
            else:
                row = conn.execute("SELECT * FROM dataset_versions WHERE lineage_id=? ORDER BY version_id DESC LIMIT 1", (lineage_id,)).fetchone()
        return self._row(row)

    def list_versions(self, lineage_id: str, limit: int = 20):
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM dataset_versions WHERE lineage_id=? ORDER BY version_id DESC LIMIT ?", (lineage_id, limit)).fetchall()
        return [self._row(r) for r in rows]

    @staticmethod
    def _row(row):
        if not row:
            return None
        return {k: row[k] for k in row.keys()}


def compare_dataframes(current, previous) -> dict[str, Any]:
    """Return safe, explainable change metrics between two dataset snapshots."""
    if previous is None:
        return {"available": False, "message": "No previous dataset version is available."}

    current_cols = list(current.columns)
    previous_cols = list(previous.columns)
    added = [c for c in current_cols if c not in previous_cols]
    removed = [c for c in previous_cols if c not in current_cols]
    common = [c for c in current_cols if c in previous_cols]

    changes = []
    for col in common:
        a = current[col]
        b = previous[col]
        if str(a.dtype) != str(b.dtype):
            changes.append({"column": col, "type": "dtype_changed", "from": str(b.dtype), "to": str(a.dtype)})
        if a.dtype.kind in "biufc" and b.dtype.kind in "biufc":
            av = float(a.sum(skipna=True))
            bv = float(b.sum(skipna=True))
            delta = av - bv
            pct = (delta / abs(bv) * 100) if bv != 0 else None
            if abs(delta) > 1e-12:
                changes.append({"column": col, "type": "numeric_total_changed", "previous": bv, "current": av, "delta": delta, "percent_change": pct})
        else:
            a_missing = int(a.isna().sum())
            b_missing = int(b.isna().sum())
            if a_missing != b_missing:
                changes.append({"column": col, "type": "missing_values_changed", "previous": b_missing, "current": a_missing, "delta": a_missing - b_missing})
            a_unique = int(a.nunique(dropna=True))
            b_unique = int(b.nunique(dropna=True))
            if a_unique != b_unique:
                changes.append({"column": col, "type": "unique_values_changed", "previous": b_unique, "current": a_unique, "delta": a_unique - b_unique})

    return {
        "available": True,
        "rows": {"previous": int(len(previous)), "current": int(len(current)), "delta": int(len(current)-len(previous))},
        "columns": {"previous": len(previous_cols), "current": len(current_cols), "added": added, "removed": removed},
        "changed_columns": changes,
        "change_count": len(changes) + len(added) + len(removed),
    }
