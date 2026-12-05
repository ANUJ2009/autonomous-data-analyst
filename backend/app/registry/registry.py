from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any


class AnalysisRegistry:
    """Persistent SQLite registry for datasets and completed analysis runs."""

    def __init__(self, db_path: str | Path = 'output/registry.db'):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._connect() as conn:
            conn.executescript('''
            CREATE TABLE IF NOT EXISTS datasets (
                dataset_id TEXT PRIMARY KEY,
                filename TEXT,
                fingerprint TEXT NOT NULL UNIQUE,
                rows INTEGER NOT NULL,
                columns INTEGER NOT NULL,
                column_names_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                dataset_id TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                revenue REAL,
                profit REAL,
                orders REAL,
                margin_percent REAL,
                health_score REAL,
                alert_count INTEGER,
                result_path TEXT,
                FOREIGN KEY(dataset_id) REFERENCES datasets(dataset_id)
            );
            CREATE INDEX IF NOT EXISTS idx_runs_dataset ON runs(dataset_id);
            CREATE INDEX IF NOT EXISTS idx_runs_created ON runs(created_at DESC);
            ''')

    @staticmethod
    def fingerprint(df) -> str:
        # Stable enough for a local registry: schema + CSV representation.
        payload = df.to_csv(index=False).encode('utf-8')
        return hashlib.sha256(payload).hexdigest()

    def register_dataset(self, df, filename: str | None = None) -> dict[str, Any]:
        fingerprint = self.fingerprint(df)
        with self._connect() as conn:
            row = conn.execute('SELECT * FROM datasets WHERE fingerprint=?', (fingerprint,)).fetchone()
            if row:
                conn.execute(
                    'UPDATE datasets SET filename=?, updated_at=CURRENT_TIMESTAMP WHERE dataset_id=?',
                    (filename or row['filename'], row['dataset_id'])
                )
                dataset_id = row['dataset_id']
            else:
                dataset_id = 'ds_' + fingerprint[:12]
                conn.execute(
                    '''INSERT INTO datasets(dataset_id,filename,fingerprint,rows,columns,column_names_json)
                       VALUES(?,?,?,?,?,?)''',
                    (dataset_id, filename, fingerprint, len(df), len(df.columns), json.dumps(list(df.columns)))
                )
        return self.get_dataset(dataset_id)

    def register_run(self, result: dict[str, Any], dataset_id: str) -> dict[str, Any]:
        k = result.get('kpis', {})
        h = result.get('business_health', {})
        alerts = result.get('alerts', {})
        alert_count = alerts.get('alert_count', len(alerts.get('alerts', []))) if isinstance(alerts, dict) else 0
        result_path = str(Path('output') / 'runs' / result['run_id'] / 'analysis_result.json')
        with self._connect() as conn:
            conn.execute('''
                INSERT OR REPLACE INTO runs
                (run_id,dataset_id,status,revenue,profit,orders,margin_percent,health_score,alert_count,result_path)
                VALUES(?,?,?,?,?,?,?,?,?,?)
            ''', (
                result['run_id'], dataset_id, result.get('status', 'completed'),
                k.get('revenue'), k.get('profit'), k.get('orders'), k.get('margin_percent'),
                h.get('score'), int(alert_count or 0), result_path
            ))
        return self.get_run(result['run_id'])

    def get_dataset(self, dataset_id: str):
        with self._connect() as conn:
            row = conn.execute('SELECT * FROM datasets WHERE dataset_id=?', (dataset_id,)).fetchone()
        if not row:
            return None
        return self._dataset_dict(row)

    def list_datasets(self, limit: int = 50):
        with self._connect() as conn:
            rows = conn.execute('''
                SELECT d.*, COUNT(r.run_id) AS run_count
                FROM datasets d LEFT JOIN runs r ON r.dataset_id=d.dataset_id
                GROUP BY d.dataset_id ORDER BY d.updated_at DESC LIMIT ?
            ''', (limit,)).fetchall()
        return [self._dataset_dict(r) | {'run_count': r['run_count']} for r in rows]

    def get_run(self, run_id: str):
        with self._connect() as conn:
            row = conn.execute('SELECT * FROM runs WHERE run_id=?', (run_id,)).fetchone()
        return self._run_dict(row) if row else None

    def list_runs(self, limit: int = 50, dataset_id: str | None = None):
        with self._connect() as conn:
            if dataset_id:
                rows = conn.execute('SELECT * FROM runs WHERE dataset_id=? ORDER BY created_at DESC, rowid DESC LIMIT ?', (dataset_id, limit)).fetchall()
            else:
                rows = conn.execute('SELECT * FROM runs ORDER BY created_at DESC, rowid DESC LIMIT ?', (limit,)).fetchall()
        return [self._run_dict(r) for r in rows]

    @staticmethod
    def _dataset_dict(row):
        return {
            'dataset_id': row['dataset_id'], 'filename': row['filename'], 'fingerprint': row['fingerprint'],
            'rows': row['rows'], 'columns': row['columns'],
            'column_names': json.loads(row['column_names_json']),
            'created_at': row['created_at'], 'updated_at': row['updated_at']
        }

    @staticmethod
    def _run_dict(row):
        return {
            'run_id': row['run_id'], 'dataset_id': row['dataset_id'], 'status': row['status'],
            'created_at': row['created_at'], 'revenue': row['revenue'], 'profit': row['profit'],
            'orders': row['orders'], 'margin_percent': row['margin_percent'],
            'health_score': row['health_score'], 'alert_count': row['alert_count'], 'result_path': row['result_path']
        }
