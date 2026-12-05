from __future__ import annotations

import hashlib
import io
import json
import os
import sqlite3
import time
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import pandas as pd


MAX_REMOTE_BYTES = 25 * 1024 * 1024
MAX_ROWS = 1_000_000


class ConnectorService:
    """Dependency-light ingestion layer with guarded SQL/API/cloud connectors.

    Supported sources:
      * file: local CSV/Excel
      * http: HTTP(S) CSV/JSON
      * sqlite: read-only SELECT/WITH against SQLite
      * sql: SQLAlchemy DSN supplied through an environment variable
      * s3: CSV/JSON object via boto3 (optional dependency)

    Raw credentials are never required in a connector config. Secrets should be
    referenced through environment-variable names.
    """

    @staticmethod
    def load(config: dict) -> tuple[pd.DataFrame, str]:
        kind = str(config.get("type", "")).lower().strip()
        if kind == "file":
            return ConnectorService._file(config)
        if kind == "http":
            return ConnectorService._http(config)
        if kind == "sqlite":
            return ConnectorService._sqlite(config)
        if kind == "sql":
            return ConnectorService._sql(config)
        if kind == "s3":
            return ConnectorService._s3(config)
        raise ValueError("Unsupported connector type. Use file, http, sqlite, sql, or s3.")

    @staticmethod
    def inspect(config: dict) -> dict:
        started = time.perf_counter()
        df, source_name = ConnectorService.load(config)
        elapsed = round((time.perf_counter() - started) * 1000, 2)
        sample = df.head(5).to_dict(orient="records")
        schema = [(str(c), str(df[c].dtype)) for c in df.columns]
        fingerprint = hashlib.sha256(
            json.dumps({"columns": schema, "rows": len(df), "sample": sample}, default=str, sort_keys=True).encode()
        ).hexdigest()
        return {
            "source_name": source_name,
            "rows": int(len(df)),
            "columns": int(len(df.columns)),
            "columns_list": [str(c) for c in df.columns],
            "dtypes": {str(c): str(df[c].dtype) for c in df.columns},
            "elapsed_ms": elapsed,
            "schema_fingerprint": fingerprint,
        }

    @staticmethod
    def _validate_rows(config: dict) -> int:
        value = int(config.get("max_rows", MAX_ROWS))
        return max(1, min(value, MAX_ROWS))

    @staticmethod
    def _file(config):
        path = Path(str(config.get("path", "")).strip()).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"Source file not found: {path}")
        if path.suffix.lower() == ".csv":
            df = pd.read_csv(path, nrows=ConnectorService._validate_rows(config))
        elif path.suffix.lower() in {".xlsx", ".xls"}:
            df = pd.read_excel(path)
            if len(df) > ConnectorService._validate_rows(config):
                df = df.head(ConnectorService._validate_rows(config))
        else:
            raise ValueError("File connector supports CSV or Excel files.")
        return df, path.name

    @staticmethod
    def _http(config):
        url = str(config.get("url", "")).strip()
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("HTTP connector requires a valid http(s) URL.")
        headers = {"User-Agent": "Autonomous-Data-Analyst/62"}
        for header, env_name in (config.get("headers_env") or {}).items():
            value = os.getenv(str(env_name))
            if value:
                headers[str(header)] = value
        accept = str(config.get("format", "auto")).lower()
        if accept == "json":
            headers["Accept"] = "application/json"
        elif accept == "csv":
            headers["Accept"] = "text/csv"
        req = Request(url, headers=headers)
        timeout = max(2, min(int(config.get("timeout_seconds", 20)), 60))
        with urlopen(req, timeout=timeout) as response:
            body = response.read(MAX_REMOTE_BYTES + 1)
            content_type = response.headers.get("Content-Type", "").lower()
        if len(body) > MAX_REMOTE_BYTES:
            raise ValueError("Remote dataset exceeds the 25 MB connector limit.")
        fmt = accept
        if fmt == "auto":
            fmt = "json" if "json" in content_type or url.lower().split("?")[0].endswith(".json") else "csv"
        if fmt == "json":
            payload = json.loads(body.decode("utf-8"))
            if isinstance(payload, dict):
                records_key = config.get("records_key")
                if records_key:
                    for part in str(records_key).split("."):
                        if not isinstance(payload, dict) or part not in payload:
                            raise ValueError(f"JSON records key not found: {records_key}")
                        payload = payload[part]
                elif "data" in payload and isinstance(payload["data"], list):
                    payload = payload["data"]
            if not isinstance(payload, list):
                raise ValueError("JSON connector expects a list of row objects.")
            df = pd.json_normalize(payload).head(ConnectorService._validate_rows(config))
            return df, urlparse(url).path.rsplit("/", 1)[-1] or "remote.json"
        df = pd.read_csv(io.BytesIO(body), nrows=ConnectorService._validate_rows(config))
        return df, urlparse(url).path.rsplit("/", 1)[-1] or "remote.csv"

    @staticmethod
    def _validate_read_query(query: str) -> str:
        q = str(query or "").strip()
        if not q:
            raise ValueError("A read-only SELECT/WITH query is required.")
        if not q.lower().startswith(("select", "with")):
            raise ValueError("SQL connector only permits SELECT/WITH read queries.")
        forbidden = (";", "--", "/*", "attach ", "pragma ", "create ", "drop ", "alter ", "insert ", "update ", "delete ", "replace ", "truncate ")
        lower = q.lower()
        if any(token in lower for token in forbidden):
            raise ValueError("Unsafe SQL detected. Use one read-only SELECT/WITH statement without SQL control commands.")
        return q

    @staticmethod
    def _sqlite(config):
        path = Path(str(config.get("path", "")).strip()).expanduser()
        query = ConnectorService._validate_read_query(config.get("query", ""))
        if not path.is_file():
            raise FileNotFoundError(f"SQLite database not found: {path}")
        with sqlite3.connect(path) as conn:
            df = pd.read_sql_query(query, conn)
        return df.head(ConnectorService._validate_rows(config)), path.stem + ".sqlite"

    @staticmethod
    def _sql(config):
        env_name = str(config.get("dsn_env", "")).strip()
        if not env_name:
            raise ValueError("SQL connector requires dsn_env; raw DSNs are not stored in connector configuration.")
        dsn = os.getenv(env_name)
        if not dsn:
            raise ValueError(f"SQL DSN environment variable is not set: {env_name}")
        query = ConnectorService._validate_read_query(config.get("query", ""))
        try:
            from sqlalchemy import create_engine
        except ImportError as exc:
            raise RuntimeError("SQL connector requires SQLAlchemy. Install requirements.txt first.") from exc
        engine = create_engine(dsn, pool_pre_ping=True)
        try:
            with engine.connect() as conn:
                df = pd.read_sql_query(query, conn)
        finally:
            engine.dispose()
        return df.head(ConnectorService._validate_rows(config)), "sql:" + env_name

    @staticmethod
    def _s3(config):
        bucket = str(config.get("bucket", "")).strip()
        key = str(config.get("key", "")).strip()
        if not bucket or not key:
            raise ValueError("S3 connector requires bucket and key.")
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError("S3 connector requires boto3. Install requirements.txt first.") from exc
        kwargs = {}
        region = str(config.get("region", "")).strip()
        if region:
            kwargs["region_name"] = region
        client = boto3.client("s3", **kwargs)
        head = client.head_object(Bucket=bucket, Key=key)
        if int(head.get("ContentLength", 0)) > MAX_REMOTE_BYTES:
            raise ValueError("S3 dataset exceeds the 25 MB connector limit.")
        body = client.get_object(Bucket=bucket, Key=key)["Body"].read(MAX_REMOTE_BYTES + 1)
        if len(body) > MAX_REMOTE_BYTES:
            raise ValueError("S3 dataset exceeds the 25 MB connector limit.")
        suffix = Path(key).suffix.lower()
        if suffix == ".json":
            payload = json.loads(body.decode("utf-8"))
            if isinstance(payload, dict) and isinstance(payload.get("data"), list):
                payload = payload["data"]
            if not isinstance(payload, list):
                raise ValueError("S3 JSON connector expects a list of row objects.")
            df = pd.json_normalize(payload)
        elif suffix == ".csv":
            df = pd.read_csv(io.BytesIO(body))
        else:
            raise ValueError("S3 connector supports CSV or JSON objects only.")
        return df.head(ConnectorService._validate_rows(config)), f"s3://{bucket}/{key}"
