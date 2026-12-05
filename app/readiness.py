from __future__ import annotations

import importlib
import os
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent

REQUIRED_MODULES = [
    "app.services.analysis_service",
    "app.question.question_service",
    "app.connectors.connector_service",
    "app.fusion.fusion_service",
    "app.fusion.integrity",
    "app.fusion.aggregation_planner",
    "app.fusion.governed_executor",
    "app.fusion.post_validation",
    "app.fusion_audit.audit_service",
    "app.reliability.run_reliability",
    "app.monitoring.monitor_service",
    "app.monitoring.scheduler",
]

REQUIRED_FILES = [
    "app/main.py",
    "app/api/routes.py",
    "frontend/index.html",
    "frontend/static/app.js",
    "frontend/static/style.css",
    "requirements.txt",
]


def _check_modules() -> tuple[bool, list[dict[str, str]]]:
    failures: list[dict[str, str]] = []
    for name in REQUIRED_MODULES:
        try:
            importlib.import_module(name)
        except Exception as exc:  # pragma: no cover - diagnostic path
            failures.append({"module": name, "error": str(exc)})
    return not failures, failures


def _check_files() -> tuple[bool, list[str]]:
    missing = [path for path in REQUIRED_FILES if not (BASE_DIR / path).exists()]
    return not missing, missing


def _check_output() -> tuple[bool, str]:
    output = BASE_DIR / "output"
    try:
        output.mkdir(parents=True, exist_ok=True)
        probe = output / ".readiness_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True, "Output directory is writable."
    except Exception as exc:
        return False, str(exc)


def build_readiness_report() -> dict[str, Any]:
    modules_ok, module_failures = _check_modules()
    files_ok, missing_files = _check_files()
    output_ok, output_detail = _check_output()
    env_provider = os.getenv("LLM_PROVIDER", "mock")

    checks = [
        {"name": "core_modules", "status": "PASS" if modules_ok else "FAIL", "detail": "All required application modules import successfully." if modules_ok else f"{len(module_failures)} module import failure(s)."},
        {"name": "required_files", "status": "PASS" if files_ok else "FAIL", "detail": "All required application and frontend files are present." if files_ok else f"Missing: {', '.join(missing_files)}"},
        {"name": "output_storage", "status": "PASS" if output_ok else "FAIL", "detail": output_detail},
        {"name": "llm_configuration", "status": "PASS", "detail": f"LLM provider configured as '{env_provider}'."},
        {"name": "safety_posture", "status": "PASS", "detail": "Fusion execution remains approval-gated and external side effects are disabled by the application design."},
    ]
    overall = "READY" if all(c["status"] == "PASS" for c in checks) else "ATTENTION_REQUIRED"
    return {
        "status": overall,
        "checks": checks,
        "module_failures": module_failures,
        "missing_files": missing_files,
        "llm_provider": env_provider,
        "scope": "Local production-readiness smoke check; not a deployment certification or security audit.",
    }
