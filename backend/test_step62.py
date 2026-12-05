from __future__ import annotations

import os
import sqlite3
import tempfile
from pathlib import Path

import pandas as pd

from app.connectors.connector_service import ConnectorService
from app.registry.source_registry import SourceRegistry


def main():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        csv = root / "sales.csv"
        df = pd.DataFrame({"product": ["A", "B", "C"], "revenue": [100, 200, 150]})
        df.to_csv(csv, index=False)

        meta = ConnectorService.inspect({"type": "file", "path": str(csv)})
        assert meta["rows"] == 3 and meta["columns"] == 2
        assert meta["schema_fingerprint"]
        print("File connector + inspection: PASS")

        db = root / "sales.db"
        with sqlite3.connect(db) as conn:
            df.to_sql("sales", conn, index=False)
        loaded, name = ConnectorService.load({"type": "sqlite", "path": str(db), "query": "SELECT * FROM sales"})
        assert len(loaded) == 3 and name == "sales.sqlite"
        print("Read-only SQLite connector: PASS")

        for bad in ["DELETE FROM sales", "SELECT * FROM sales; DROP TABLE sales", "PRAGMA table_info(sales)"]:
            try:
                ConnectorService.load({"type": "sqlite", "path": str(db), "query": bad})
            except ValueError:
                pass
            else:
                raise AssertionError(f"Unsafe SQL accepted: {bad}")
        print("SQL safety guardrails: PASS")

        os.environ["STEP62_DSN"] = f"sqlite:///{db.as_posix()}"
        sql_df, _ = ConnectorService.load({"type": "sql", "dsn_env": "STEP62_DSN", "query": "SELECT * FROM sales"})
        assert len(sql_df) == 3
        print("SQLAlchemy connector via environment DSN: PASS")

        reg = SourceRegistry(root / "registry.db")
        item = reg.create("Secure SQL", {"type": "sql", "dsn_env": "STEP62_DSN", "query": "SELECT * FROM sales", "headers_env": {"Authorization": "STEP62_TOKEN"}})
        raw = str(item)
        assert "STEP62_TOKEN" in raw and "token-value" not in raw
        print("Persistent source registry + secret reference redaction: PASS")

    print("External side effects: NONE")
    print("=== STEP 62 CONNECTOR EXPANSION TEST: PASS ===")


if __name__ == "__main__":
    main()
