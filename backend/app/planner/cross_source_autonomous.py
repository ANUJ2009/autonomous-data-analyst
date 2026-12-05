from __future__ import annotations

from collections import deque
from typing import Any

from app.relationship.relationship_service import RelationshipService
from app.planner.cross_source_agent import answer_cross_source_question
from app.planner.cross_source_multi_step import answer_cross_source_multi_step


def _adj(graph: dict[str, Any]) -> dict[str, list[tuple[str, dict[str, Any]]]]:
    adj: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for edge in graph.get("edges", []):
        a, b = edge["left_source_id"], edge["right_source_id"]
        adj.setdefault(a, []).append((b, edge))
        adj.setdefault(b, []).append((a, edge))
    return adj


def _norm(s: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def _path_score(path: list[dict[str, Any]], question: str) -> float:
    if not path:
        return -1.0
    confidence = min(float(e.get("confidence", 0.0)) for e in path)
    # Prefer fewer hops, then stronger evidence. The tiny question bonus only
    # breaks ties and never overrides a materially stronger relationship.
    q = _norm(question)
    text = " ".join(
        f"{e.get('left_key','')} {e.get('right_key','')} {e.get('relationship','')} {e.get('reason','')}"
        for e in path
    )
    bonus = 0.01 * len(set(q.split()) & set(_norm(text).split()))
    return confidence + bonus - 0.03 * (len(path) - 1)


def _candidate_paths(graph: dict[str, Any], starts: list[str], targets: list[str], max_hops: int = 4) -> list[list[dict[str, Any]]]:
    adj = _adj(graph)
    target_set = set(targets)
    found: list[list[dict[str, Any]]] = []
    for start in starts:
        queue = deque([(start, [], {start})])
        while queue:
            node, path, seen = queue.popleft()
            if path and node in target_set:
                found.append(path)
                continue
            if len(path) >= max_hops:
                continue
            for nxt, edge in adj.get(node, []):
                if nxt in seen:
                    continue
                queue.append((nxt, path + [edge], seen | {nxt}))
    return found


def _classify_nodes(graph: dict[str, Any], question: str) -> tuple[list[str], list[str]]:
    q = _norm(question)
    activity_hints = [h for h in ("comment", "post", "order", "transaction", "event", "activity") if h in q]
    target_hints = [h for h in ("company", "user", "customer", "city", "username", "email", "region", "product") if h in q]
    activity: list[tuple[float, str]] = []
    target: list[tuple[float, str]] = []
    for n in graph.get("nodes", []):
        sid = n["source_id"]
        text = _norm(n.get("name", "")) + " " + " ".join(_norm(c.get("column", "")) for c in n.get("column_semantics", []))
        a = sum(3.0 for h in activity_hints if h in text)
        t = sum(3.0 for h in target_hints if h in text)
        # Dimension columns make a source a better target; explicit entity names win.
        if any(role in text for role in ("geography", "product", "category")):
            t += 0.2
        activity.append((a, sid))
        target.append((t, sid))
    return [s for score, s in sorted(activity, reverse=True) if score > 0], [s for score, s in sorted(target, reverse=True) if score > 0]


def answer_autonomous_cross_source(question: str, source_ids: list[str] | None = None, run_id: str | None = None) -> dict[str, Any]:
    if not str(question).strip():
        raise ValueError("Please enter a cross-source question.")
    graph = RelationshipService().build_graph(source_ids)
    nodes = {n["source_id"]: n for n in graph.get("nodes", [])}
    if not graph.get("edges"):
        raise ValueError("No evidence-backed relationship is available for autonomous cross-source reasoning.")

    activities, targets = _classify_nodes(graph, question)
    candidates = _candidate_paths(graph, activities or list(nodes), targets or list(nodes), max_hops=4)
    if not candidates:
        # Fall back to the strongest single relationship. This preserves the
        # proven Step 44 behavior for questions whose wording is underspecified.
        result = answer_cross_source_question(question, source_ids, run_id)
        decision = {
            "mode": "two_source",
            "reason": "No explicit multi-hop target path was confidently inferred; selected the strongest evidence-backed relationship.",
            "path_length": 1,
        }
    else:
        chosen = max(candidates, key=lambda p: _path_score(p, question))
        selected = []
        for edge in chosen:
            for sid in (edge["left_source_id"], edge["right_source_id"]):
                if sid not in selected:
                    selected.append(sid)
        if len(chosen) >= 2:
            result = answer_cross_source_multi_step(question, selected, run_id)
            decision = {
                "mode": "multi_hop",
                "reason": "The question and relationship graph require a multi-hop evidence-backed path.",
                "path_length": len(chosen),
            }
        else:
            result = answer_cross_source_question(question, selected, run_id)
            decision = {
                "mode": "two_source",
                "reason": "A direct evidence-backed relationship is sufficient for the question.",
                "path_length": 1,
            }

    result["autonomous_cross_source"] = {
        "decision": decision,
        "available_sources": len(nodes),
        "available_relationships": len(graph.get("edges", [])),
        "automatic_routing": True,
        "guardrail": "Only evidence-backed registered relationships are eligible; no relationship is inferred without supporting data.",
        "tool_chain": ["source_discovery", "relationship_graph", "question_semantics", "path_search", "path_scoring", "analysis_routing", "evidence_validation"],
    }
    return result
