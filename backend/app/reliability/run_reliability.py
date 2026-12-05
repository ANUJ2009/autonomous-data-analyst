from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from uuid import uuid4

import pandas as pd

DB_PATH = Path('output') / 'reliability.db'


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class RunReliabilityService:
    """Persistent run lifecycle, failure evidence, and safe retry support."""

    def __init__(self, db_path: str | Path = DB_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """Open and always close SQLite connections (important on Windows cleanup)."""
        con = sqlite3.connect(self.db_path)
        try:
            yield con
            con.commit()
        finally:
            con.close()

    def _init_db(self):
        with self._connection() as con:
            con.execute('''
                CREATE TABLE IF NOT EXISTS run_reliability (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempt INTEGER NOT NULL DEFAULT 1,
                    started_at TEXT,
                    finished_at TEXT,
                    error_type TEXT,
                    error_message TEXT,
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                )
            ''')
            con.execute('CREATE INDEX IF NOT EXISTS idx_run_reliability_run ON run_reliability(run_id)')
            con.execute('CREATE INDEX IF NOT EXISTS idx_run_reliability_status ON run_reliability(status)')

    def begin(self, run_id: str, metadata: dict[str, Any] | None = None) -> dict:
        metadata = metadata or {}
        with self._connection() as con:
            row = con.execute(
                'SELECT COALESCE(MAX(attempt), 0) FROM run_reliability WHERE run_id=?',
                (run_id,),
            ).fetchone()
            attempt = int(row[0] or 0) + 1
            con.execute(
                '''INSERT INTO run_reliability
                   (run_id,status,attempt,started_at,metadata_json)
                   VALUES (?,?,?,?,?)''',
                (run_id, 'running', attempt, _now(), json.dumps(metadata, default=str)),
            )
        return self.latest(run_id)

    def complete(self, run_id: str, metadata: dict[str, Any] | None = None) -> dict:
        self._finish(run_id, 'completed', None, None, metadata)
        return self.latest(run_id)

    def fail(self, run_id: str, exc: Exception, metadata: dict[str, Any] | None = None) -> dict:
        self._finish(run_id, 'failed', type(exc).__name__, str(exc), metadata)
        return self.latest(run_id)

    def _finish(
        self,
        run_id: str,
        status: str,
        error_type: str | None,
        error_message: str | None,
        metadata: dict[str, Any] | None,
    ):
        with self._connection() as con:
            row = con.execute(
                'SELECT id, metadata_json FROM run_reliability WHERE run_id=? ORDER BY id DESC LIMIT 1',
                (run_id,),
            ).fetchone()
            if not row:
                raise KeyError(f'Run {run_id} has no reliability record.')
            old_meta = json.loads(row[1] or '{}')
            old_meta.update(metadata or {})
            con.execute(
                '''UPDATE run_reliability
                   SET status=?, finished_at=?, error_type=?, error_message=?, metadata_json=?
                   WHERE id=?''',
                (
                    status,
                    _now(),
                    error_type,
                    error_message,
                    json.dumps(old_meta, default=str),
                    row[0],
                ),
            )

    def latest(self, run_id: str) -> dict:
        with self._connection() as con:
            con.row_factory = sqlite3.Row
            row = con.execute(
                'SELECT * FROM run_reliability WHERE run_id=? ORDER BY id DESC LIMIT 1',
                (run_id,),
            ).fetchone()
        if not row:
            raise KeyError(f'Run {run_id} not found.')
        return self._row(row)

    def list(self, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 500))
        with self._connection() as con:
            con.row_factory = sqlite3.Row
            rows = con.execute(
                'SELECT * FROM run_reliability ORDER BY id DESC LIMIT ?',
                (limit,),
            ).fetchall()
        return [self._row(r) for r in rows]

    def recoverable(self, limit: int = 100) -> list[dict]:
        items = self.list(limit * 2)
        seen = set()
        out = []
        for item in items:
            if item['run_id'] in seen:
                continue
            seen.add(item['run_id'])
            if item['status'] == 'failed':
                run_dir = Path('output') / 'runs' / item['run_id']
                if (run_dir / 'dataset.csv').exists():
                    out.append(item)
            if len(out) >= limit:
                break
        return out

    def retry(self, run_id: str) -> dict:
        """Retry a failed run from its persisted dataset snapshot; never mutates the failed run."""
        previous = self.latest(run_id)
        if previous['status'] != 'failed':
            raise ValueError('Only failed runs can be retried.')
        dataset_path = Path('output') / 'runs' / run_id / 'dataset.csv'
        if not dataset_path.exists():
            raise FileNotFoundError(f'Persisted dataset snapshot not found for run {run_id}.')

        from app.services.analysis_service import run_full_analysis
        new_run_id = uuid4().hex[:10]
        df = pd.read_csv(dataset_path)
        self.begin(new_run_id, {'retry_of': run_id, 'source': str(dataset_path)})
        try:
            result = run_full_analysis(df, run_id=new_run_id, filename=f'retry_of_{run_id}.csv')
            self.complete(new_run_id, {'retry_of': run_id})
            return {'retry_of': run_id, 'run_id': new_run_id, 'status': 'completed', 'result': result}
        except Exception as exc:
            self.fail(new_run_id, exc, {'retry_of': run_id})
            raise

    @staticmethod
    def _row(row) -> dict:
        d = dict(row)
        d['metadata'] = json.loads(d.pop('metadata_json') or '{}')
        return d
