from __future__ import annotations
import re
from pathlib import Path

MAX_UPLOAD_BYTES = 50 * 1024 * 1024
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,100}$")
ALLOWED_SUFFIXES = {".csv", ".xlsx", ".xls"}


def validate_run_id(run_id: str) -> str:
    if not isinstance(run_id, str) or not SAFE_ID_RE.fullmatch(run_id):
        raise ValueError("Invalid run id format.")
    return run_id


def validate_filename(filename: str | None) -> str:
    raw = filename or "dataset.csv"
    name = Path(raw.replace("\\", "/")).name
    if raw != name or name in {"", ".", ".."}:
        raise ValueError("Invalid filename.")
    if Path(name).suffix.lower() not in ALLOWED_SUFFIXES:
        raise ValueError("Unsupported file type. Use CSV or Excel (.xlsx/.xls).")
    return name
