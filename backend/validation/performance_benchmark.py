"""Step 72 performance/scale benchmark for the autonomous analysis pipeline."""
from __future__ import annotations

import json
import os
import sys
import time
import tracemalloc
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent
BACKEND = ROOT.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
DATA = ROOT / "datasets"

from app.services.analysis_service import run_full_analysis

CASES = [
    ("ecommerce", "ecommerce.csv"),
    ("finance", "finance.csv"),
    ("marketing", "marketing.csv"),
    ("operations", "operations.csv"),
    ("large_ecommerce_5k", "large_ecommerce_5k.csv"),
]


def benchmark_case(name: str, filename: str) -> dict:
    path = DATA / filename
    df = pd.read_csv(path)
    tracemalloc.start()
    started = time.perf_counter()
    result = run_full_analysis(df, filename=f"benchmark_{filename}")
    elapsed = time.perf_counter() - started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    return {
        "dataset": name,
        "rows": int(df.shape[0]),
        "columns": int(df.shape[1]),
        "seconds": round(elapsed, 3),
        "peak_memory_mb": round(peak / (1024 * 1024), 2),
        "run_id": result.get("run_id"),
        "insights": len(result.get("insights", [])),
        "charts": len(result.get("charts", [])),
        "tasks_completed": result.get("orchestration", {}).get("completed", 0),
        "tasks_failed": result.get("orchestration", {}).get("failed", 0),
    }


def run_benchmark() -> dict:
    results = [benchmark_case(*case) for case in CASES]
    large = next(r for r in results if r["dataset"] == "large_ecommerce_5k")
    return {
        "step": 72,
        "results": results,
        "gates": {
            "all_runs_completed": all(r["tasks_failed"] == 0 for r in results),
            "large_5k_runtime_under_30s": large["seconds"] < 30,
            "large_5k_peak_memory_under_256mb": large["peak_memory_mb"] < 256,
            "large_5k_produced_charts": large["charts"] > 0,
        },
    }


if __name__ == "__main__":
    payload = run_benchmark()
    print(json.dumps(payload, indent=2))
