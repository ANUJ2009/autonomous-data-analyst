from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class ConversationMemory:
    """Small run-scoped persistent memory for analytical follow-up questions."""

    def __init__(self, run_dir: str | Path):
        self.run_dir = Path(run_dir)
        self.path = self.run_dir / "conversation.jsonl"
        self.run_dir.mkdir(parents=True, exist_ok=True)

    def load(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        rows: list[dict[str, Any]] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(line)
                if isinstance(item, dict):
                    rows.append(item)
            except json.JSONDecodeError:
                continue
        return rows

    def append(self, question: str, result: dict[str, Any]) -> None:
        item = {"question": question, "result": result}
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(item, ensure_ascii=False, default=str) + "\n")

    def last(self) -> dict[str, Any] | None:
        rows = self.load()
        return rows[-1] if rows else None
