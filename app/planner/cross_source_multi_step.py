from __future__ import annotations

import re
from collections import deque
from pathlib import Path
from typing import Any

import pandas as pd

from app.connectors.connector_service import ConnectorService
from app.registry.source_registry import SourceRegistry
from app.relationship.relationship_service import RelationshipService
from app.fusion.fusion_service import FusionService


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def _tokens(text: str) -> set[str]:
    return set(_norm(text).split())


def _load_sources(source_ids: list[str] | None = None):
    reg = SourceRegistry()
    items = reg.list(100)
    if source_ids:
        wanted = set(source_ids)
        items = [x for x in items if x["source_id"] in wanted]
    frames, names = {}, {}
    for item in items:
        if not item.get("enabled"):
            continue
        df, loaded = ConnectorService.load(item["config"])
        if not df.empty:
            frames[item["source_id"]] = df
            names[item["source_id"]] = item.get("name") or loaded
    return frames, names


def _edge_neighbors(graph: dict[str, Any]) -> dict[str, list[tuple[str, dict[str, Any]]]]:
    adj: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for e in graph.get("edges", []):
        a, b = e["left_source_id"], e["right_source_id"]
        adj.setdefault(a, []).append((b, e))
        adj.setdefault(b, []).append((a, e))
    return adj


def _source_score(source_id: str, node: dict[str, Any], question: str, activity: bool) -> float:
    q = _tokens(question)
    text = _tokens(node.get("name", ""))
    text |= {_norm(c.get("column", "")).replace(" ", "") for c in node.get("column_semantics", [])}
    score = 0.0
    for t in q & text:
        score += 0.2
    for hint in ("comment", "post", "order", "transaction", "activity", "event"):
        if hint in q and hint in " ".join(text):
            score += 0.8 if activity else 0.05
    return score


def _find_target_node(graph: dict[str, Any], question: str) -> str | None:
    q = _norm(question)
    candidates=[]
    for n in graph.get("nodes", []):
        text=_norm(n.get("name", "")) + " " + " ".join(_norm(c.get("column", "")) for c in n.get("column_semantics", []))
        score=0.0
        if "company" in q and "company" in text: score += 3
        if any(x in q for x in ("city", "cities")) and "city" in text: score += 3
        if any(x in q for x in ("username", "user name")) and "username" in text: score += 3
        if any(x in q for x in ("email",)) and "email" in text: score += 3
        if any(x in q for x in ("user", "users")) and "user" in text: score += 1
        score += 0.01 * float(n.get("rows",0))
        candidates.append((score,n["source_id"]))
    return max(candidates)[1] if candidates and max(candidates)[0] > 0 else None


def _find_activity_node(graph: dict[str, Any], question: str, exclude: str | None = None) -> str | None:
    q=_norm(question)
    hints=[h for h in ("comment", "post", "order", "transaction", "event", "activity") if h in q]
    candidates=[]
    for n in graph.get("nodes", []):
        if n["source_id"]==exclude: continue
        text=_norm(n.get("name", "")) + " " + " ".join(_norm(c.get("column", "")) for c in n.get("column_semantics", []))
        score=sum(3.0 for h in hints if h in text)
        if "most" in q or "highest" in q: score += 0.2
        candidates.append((score,n["source_id"]))
    if not candidates: return None
    best=max(candidates)
    return best[1] if best[0] > 0 else None


def _path(graph: dict[str, Any], start: str, target: str, max_hops: int = 4) -> list[dict[str, Any]]:
    if start == target: return []
    adj=_edge_neighbors(graph)
    q=deque([(start, [])])
    seen={start}
    while q:
        node, edges=q.popleft()
        if len(edges)>=max_hops: continue
        for nxt, edge in adj.get(node, []):
            if nxt in seen: continue
            new=edges+[edge]
            if nxt==target: return new
            seen.add(nxt); q.append((nxt,new))
    return []


def _orient(edge: dict[str, Any], current: str, nxt: str) -> tuple[str,str]:
    if edge["left_source_id"]==current and edge["right_source_id"]==nxt:
        return edge["left_key"], edge["right_key"]
    if edge["right_source_id"]==current and edge["left_source_id"]==nxt:
        return edge["right_key"], edge["left_key"]
    raise ValueError("Relationship path is inconsistent with selected sources.")


def _join_quality(left: pd.DataFrame, right: pd.DataFrame, left_key: str, right_key: str, rows_before: int, rows_after: int) -> dict[str, Any]:
    """Measure whether a join can safely support activity aggregation.

    A many-to-many join can multiply activity rows and make counts misleading.
    We surface the risk instead of silently presenting inflated business metrics.
    """
    l_unique = bool(left[left_key].is_unique)
    r_unique = bool(right[right_key].is_unique)
    relationship = "one-to-one" if l_unique and r_unique else "many-to-one" if not l_unique and r_unique else "one-to-many" if l_unique and not r_unique else "many-to-many"
    multiplier = (rows_after / rows_before) if rows_before else 0.0
    return {
        "relationship": relationship,
        "left_key_unique": l_unique,
        "right_key_unique": r_unique,
        "row_multiplier": round(float(multiplier), 4),
        "inflation_risk": relationship == "many-to-many",
        "safe_for_activity_aggregation": relationship != "many-to-many",
    }


def _join_path(frames: dict[str,pd.DataFrame], names: dict[str,str], start: str, path: list[dict[str,Any]]) -> tuple[pd.DataFrame,list[dict[str,Any]],dict[tuple[str,str],str],set[str],dict[str,Any]]:
    current=frames[start].copy()
    current_id=start
    mapping={(start,str(c)):str(c) for c in current.columns}
    used={start}; steps=[]
    overall = {"safe": True, "inflation_risk": False, "max_row_multiplier": 1.0, "checks": []}
    for edge in path:
        nxt = edge["right_source_id"] if edge["left_source_id"]==current_id else edge["left_source_id"]
        current_key,right_key=_orient(edge,current_id,nxt)
        actual_left=mapping.get((current_id,str(current_key)),str(current_key))
        if actual_left not in current.columns:
            raise ValueError(f"Current join key is unavailable after previous transformations: {current_key}")
        right=frames[nxt].copy()
        qualified={str(c):f"{names[nxt]}__{c}" for c in right.columns}
        right=right.rename(columns=qualified)
        actual_right=qualified[str(right_key)]
        before=len(current)
        left_before=current.copy()
        quality=_join_quality(left_before, right, actual_left, actual_right, before, 0)
        current=current.merge(right,left_on=actual_left,right_on=actual_right,how="inner",suffixes=("","__dup"))
        quality["row_multiplier"] = round(float(len(current) / before), 4) if before else 0.0
        # Uniqueness is measured on the two datasets immediately before this merge.
        if quality["inflation_risk"]:
            overall["safe"] = False
            overall["inflation_risk"] = True
        overall["max_row_multiplier"] = max(overall["max_row_multiplier"], quality["row_multiplier"])
        overall["checks"].append(quality)
        for c in frames[nxt].columns:
            mapping[(nxt,str(c))]=qualified[str(c)]
        steps.append({
            "from_source_id": current_id,"to_source_id":nxt,
            "from_key":str(current_key),"to_key":str(right_key),"how":"inner",
            "relationship_confidence":edge.get("confidence"),"relationship":edge.get("relationship"),
            "reason":edge.get("reason"),"rows_before":int(before),"rows_after":int(len(current)),
            "join_quality":quality,
        })
        used.add(nxt); current_id=nxt
    return current,steps,mapping,used,overall

def _dimension_column(frames,names,mapping,target_id,question):
    q=_norm(question); df=frames[target_id]
    preferred=[]
    if "company" in q: preferred=[c for c in df.columns if "company" in _norm(c) and "name" in _norm(c)]
    elif "city" in q: preferred=[c for c in df.columns if "city" in _norm(c)]
    elif "username" in q: preferred=[c for c in df.columns if "username" in _norm(c)]
    elif "email" in q: preferred=[c for c in df.columns if "email" in _norm(c)]
    elif any(x in q for x in ("user", "users")): preferred=[c for c in df.columns if _norm(c) in ("name","username")]
    col=preferred[0] if preferred else None
    if not col:
        non_id=[c for c in df.columns if _norm(c) not in ("id","userid","postid","commentid")]
        col=non_id[0] if non_id else str(df.columns[0])
    return mapping[(target_id,str(col))], str(col)


def answer_cross_source_multi_step(question: str, source_ids: list[str] | None = None, run_id: str | None = None) -> dict[str,Any]:
    if not str(question).strip(): raise ValueError("Please enter a cross-source multi-step question.")
    graph=RelationshipService().build_graph(source_ids)
    nodes={n["source_id"]:n for n in graph.get("nodes",[])}
    if len(nodes)<3: raise ValueError("Cross-source multi-step reasoning needs at least three registered sources with evidence-backed relationships.")
    frames,names=_load_sources(source_ids)
    target=_find_target_node(graph,question)
    activity=_find_activity_node(graph,question,exclude=target)
    if not target or not activity: raise ValueError("Could not identify both an activity source and a target entity source from the question.")
    path=_path(graph,activity,target,4)
    if not path: raise ValueError("No evidence-backed relationship path connects the requested sources.")
    joined,steps,mapping,used,join_quality=_join_path(frames,names,activity,path)
    if joined.empty: raise ValueError("The selected cross-source path produced no overlapping records.")
    if not join_quality["safe"]:
        raise ValueError("Unsafe many-to-many join detected on the selected path; autonomous aggregation was blocked to prevent inflated activity counts.")
    dim_actual,dim_original=_dimension_column(frames,names,mapping,target,question)
    counts=joined.groupby(dim_actual,dropna=False).size().reset_index(name="activity_count")
    counts[dim_actual]=counts[dim_actual].fillna("Unknown").astype(str)
    counts=counts.sort_values("activity_count",ascending=False).reset_index(drop=True)
    first=counts.iloc[0]
    activity_word=next((h for h in ("comments","posts","orders","transactions","activities","events") if h.rstrip("s") in _norm(question)),"records")
    answer=f"{first[dim_actual]} has the most {activity_word} across the connected sources with {int(first['activity_count'])} records."
    if len(counts)>1:
        answer += " Top results: " + ", ".join(f"{r[dim_actual]}={int(r['activity_count'])}" for _,r in counts.head(5).iterrows()) + "."
    conf=min(float(e.get("confidence",0)) for e in path)
    return {
      "question":question,"intent":"cross_source_multi_step","answer":answer,"grounded":True,
      "note":"The answer was computed by chaining evidence-backed source relationships and aggregating connected records; observed activity does not imply causation.",
      "evidence":counts.head(25).to_dict("records"),
      "cross_source_multi_step":{
        "autonomous":True,"selected_source_ids":list(used),"selected_sources":[names[s] for s in used],
        "activity_source_id":activity,"target_source_id":target,"path_length":len(path),
        "relationship_confidence":round(conf,2),"join_steps":steps,
        "tool_chain":["relationship_graph","activity_source_selection","target_entity_selection","path_planning","join_step_1" if len(steps)>=1 else "path_planning"] + [f"join_step_{i}" for i in range(2,len(steps)+1)] + ["entity_aggregation","evidence_validation"],
        "rows_after_joins":int(len(joined)),"dimension":dim_original,
        "target_entity": names[target], "activity_entity": names[activity],
        "aggregation_basis": "connected activity rows grouped by target entity dimension",
        "join_quality":join_quality,
      }
    }
