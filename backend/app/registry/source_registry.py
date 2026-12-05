from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4


class SourceRegistry:
    """Persistent registry for reusable connector definitions.

    Secret values are never stored here. Optional HTTP headers can reference
    environment variables through ``headers_env`` (for example
    {"Authorization": "MY_API_TOKEN"}).
    """

    def __init__(self, db_path: str | Path = 'output/registry.db'):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self):
        with self._connect() as conn:
            conn.execute('''CREATE TABLE IF NOT EXISTS connector_sources (
                source_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                type TEXT NOT NULL,
                config_json TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                last_tested_at TEXT,
                last_status TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )''')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_sources_updated ON connector_sources(updated_at DESC)')

    @staticmethod
    def _safe_config(config: dict[str, Any]) -> dict[str, Any]:
        allowed = {'type', 'path', 'url', 'format', 'records_key', 'query', 'timeout_seconds', 'headers_env', 'max_rows', 'dsn_env', 'bucket', 'key', 'region'}
        out = {k: v for k, v in config.items() if k in allowed and v is not None}
        # Never accept raw secret/header values; only environment variable names.
        if 'headers_env' in out:
            if not isinstance(out['headers_env'], dict):
                raise ValueError('headers_env must be an object mapping header names to environment variable names.')
            out['headers_env'] = {str(k): str(v) for k, v in out['headers_env'].items()}
        return out

    def create(self, name: str, config: dict[str, Any]) -> dict[str, Any]:
        clean = self._safe_config(config)
        kind = str(clean.get('type', '')).lower().strip()
        if kind not in {'file', 'http', 'sqlite', 'sql', 's3'}:
            raise ValueError('Source type must be file, http, sqlite, sql, or s3.')
        source_id = 'src_' + uuid4().hex[:10]
        label = name.strip() or clean.get('path') or clean.get('url') or source_id
        with self._connect() as conn:
            conn.execute('INSERT INTO connector_sources(source_id,name,type,config_json) VALUES(?,?,?,?)',
                         (source_id, label, kind, json.dumps(clean)))
        return self.get(source_id)

    def get(self, source_id: str):
        with self._connect() as conn:
            row = conn.execute('SELECT * FROM connector_sources WHERE source_id=?', (source_id,)).fetchone()
        return self._dict(row) if row else None

    def list(self, limit: int = 100):
        limit = max(1, min(int(limit), 200))
        with self._connect() as conn:
            rows = conn.execute('SELECT * FROM connector_sources ORDER BY updated_at DESC LIMIT ?', (limit,)).fetchall()
        return [self._dict(r) for r in rows]

    def set_status(self, source_id: str, status: str):
        with self._connect() as conn:
            cur = conn.execute('UPDATE connector_sources SET last_tested_at=CURRENT_TIMESTAMP,last_status=?,updated_at=CURRENT_TIMESTAMP WHERE source_id=?',
                               (status, source_id))
            if cur.rowcount == 0:
                raise KeyError(source_id)
        return self.get(source_id)

    def set_enabled(self, source_id: str, enabled: bool):
        with self._connect() as conn:
            cur = conn.execute('UPDATE connector_sources SET enabled=?,updated_at=CURRENT_TIMESTAMP WHERE source_id=?',
                               (1 if enabled else 0, source_id))
            if cur.rowcount == 0:
                raise KeyError(source_id)
        return self.get(source_id)

    @staticmethod
    def _dict(row):
        if not row:
            return None
        d = dict(row)
        d['enabled'] = bool(d['enabled'])
        d['config'] = json.loads(d.pop('config_json'))
        # UI gets metadata, not secret values.
        if 'headers_env' in d['config']:
            d['config']['headers_env'] = {k: '•••• env:' + v for k, v in d['config']['headers_env'].items()}
        return d
