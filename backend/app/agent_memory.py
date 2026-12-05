from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

class AgentMemory:
    """Persistent, run-scoped analytical memory. Stores questions and compact outcomes, not secrets."""
    def __init__(self, run_dir: str | Path):
        self.run_dir = Path(run_dir)
        self.path = self.run_dir / "agent_memory.jsonl"
        self.run_dir.mkdir(parents=True, exist_ok=True)

    def load(self, limit: int = 20) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        rows = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(line)
                if isinstance(item, dict): rows.append(item)
            except json.JSONDecodeError:
                continue
        return rows[-max(1, limit):]

    def append(self, question: str, result: dict[str, Any]) -> None:
        answer = str(result.get("answer") or "")
        item = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "question": question,
            "intent": (result.get("agent") or {}).get("intent") or result.get("intent") or "analysis",
            "answer": answer[:2000],
            "grounded": bool(result.get("grounded", False)),
            "evidence_keys": list((result.get("evidence") or {}).keys())[:30] if isinstance(result.get("evidence"), dict) else [],
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(item, ensure_ascii=False, default=str) + "\n")

    def context(self, limit: int = 5) -> list[dict[str, Any]]:
        return self.load(limit)
