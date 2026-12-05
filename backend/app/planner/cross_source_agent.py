from __future__ import annotations

import re
from typing import Any

from app.relationship.relationship_service import RelationshipService
from app.entity.entity_qa import answer_entity_question


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()


def _score_edge(edge: dict[str, Any], question: str, nodes: dict[str, dict[str, Any]]) -> float:
    q = _norm(question)
    score = float(edge.get("confidence", 0.0))
    left = nodes.get(edge.get("left_source_id"), {})
    right = nodes.get(edge.get("right_source_id"), {})
    left_text = _norm(left.get("name", "")) + " " + " ".join(_norm(c.get("column", "")) for c in left.get("column_semantics", []))
    right_text = _norm(right.get("name", "")) + " " + " ".join(_norm(c.get("column", "")) for c in right.get("column_semantics", []))
    # The question's requested parent dimension should be present on one side.
    for token, bonus in (("company", 0.25), ("city", 0.18), ("username", 0.18), ("email", 0.15), ("name", 0.08), ("user", 0.08)):
        if token in q and token in (left_text + " " + right_text):
            score += bonus
    # Activity source hints.
    for token, bonus in (("post", 0.16), ("order", 0.16), ("transaction", 0.12), ("activity", 0.06)):
        if token in q and token in (left_text + " " + right_text):
            score += bonus
    return min(1.0, score)


def answer_cross_source_question(question: str, source_ids: list[str] | None = None, run_id: str | None = None) -> dict[str, Any]:
    if not str(question).strip():
        raise ValueError("Please enter a cross-source question.")
    graph = RelationshipService().build_graph(source_ids)
    nodes = {n["source_id"]: n for n in graph.get("nodes", [])}
    edges = graph.get("edges", [])
    if not edges:
        raise ValueError("No evidence-backed relationship is available for autonomous cross-source reasoning.")

    ranked = sorted(edges, key=lambda e: (-_score_edge(e, question, nodes), -float(e.get("confidence", 0))))
    chosen = ranked[0]
    selected = [chosen["left_source_id"], chosen["right_source_id"]]
    result = answer_entity_question(question, source_ids=selected, run_id=run_id)
    result["cross_source"] = {
        "autonomous": True,
        "selected_source_ids": selected,
        "selected_sources": [nodes[s]["name"] for s in selected if s in nodes],
        "selected_relationship": {
            "left_key": chosen["left_key"],
            "right_key": chosen["right_key"],
            "confidence": chosen["confidence"],
            "relationship": chosen.get("relationship"),
            "reason": chosen.get("reason"),
        },
        "candidate_count": len(edges),
        "tool_chain": ["relationship_graph", "relationship_selection", "entity_join", "entity_aggregation", "evidence_validation"],
    }
    return result
