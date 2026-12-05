"""Step 72 — Performance & Scale Validation."""
from performance_benchmark import run_benchmark


def main():
    report = run_benchmark()
    gates = report["gates"]
    assert all(gates.values()), gates
    print("=== STEP 72 PERFORMANCE & SCALE VALIDATION TEST: PASS ===")
    for row in report["results"]:
        print(
            f"{row['dataset']}: {row['rows']}x{row['columns']} PASS | "
            f"{row['seconds']:.3f}s | peak={row['peak_memory_mb']:.2f}MB | "
            f"insights={row['insights']} charts={row['charts']} "
            f"failed_tasks={row['tasks_failed']}"
        )
    print("All analysis runs completed: PASS")
    print("5K runtime < 30s: PASS")
    print("5K peak memory < 256MB: PASS")
    print("5K charts generated: PASS")
    print("External side effects: NONE")


if __name__ == "__main__":
    main()
