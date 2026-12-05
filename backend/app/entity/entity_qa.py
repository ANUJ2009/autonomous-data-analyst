from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px

from app.entity.entity_service import EntityModelService
from app.registry.source_registry import SourceRegistry
from app.connectors.connector_service import ConnectorService
from app.visualization.chart_export import write_animated_chart


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def _load_sources(source_ids: list[str] | None = None):
    registry = SourceRegistry()
    items = registry.list(100)
    if source_ids:
        wanted = set(source_ids)
        items = [x for x in items if x["source_id"] in wanted]
    frames, names = {}, {}
    for item in items:
        if not item.get("enabled"):
            continue
        df, loaded_name = ConnectorService.load(item["config"])
        if not df.empty:
            frames[item["source_id"]] = df
            names[item["source_id"]] = item.get("name") or loaded_name
    return frames, names


def _relationship(frames, names):
    model = EntityModelService().build_model(list(frames))
    rels = model.get("relationships", [])
    if not rels:
        raise ValueError("No evidence-backed entity relationship is available. Build the Entity Model first.")
    # Prefer FK-like relationships (non-generic id) and highest confidence.
    rels = sorted(rels, key=lambda r: (str(r["left_key"]).lower() == "id" and str(r["right_key"]).lower() == "id", -r.get("confidence", 0)))
    return rels[0], model


def _find_column(df: pd.DataFrame, hints: list[str]) -> str | None:
    for col in df.columns:
        n = _norm(col)
        if any(h in n for h in hints):
            return str(col)
    return None


def _parent_dimension(df: pd.DataFrame, question: str) -> str:
    q = _norm(question)
    # Specific nested business attributes first.
    if any(x in q for x in ("city", "cities")):
        c = _find_column(df, ["city"])
        if c: return c
    if "company" in q:
        c = _find_column(df, ["company name", "company"])
        if c: return c
    if any(x in q for x in ("username", "user name")):
        c = _find_column(df, ["username"])
        if c: return c
    if any(x in q for x in ("email",)):
        c = _find_column(df, ["email"])
        if c: return c
    if any(x in q for x in ("name", "users", "user")):
        c = _find_column(df, ["name", "username"])
        if c: return c
    pk = _find_column(df, ["id"])
    return pk or str(df.columns[0])


def _chart(frame: pd.DataFrame, x: str, y: str, title: str, output_root: Path, run_id: str | None) -> str | None:
    if not run_id:
        return None
    out = output_root / "questions"
    out.mkdir(parents=True, exist_ok=True)
    fig = px.bar(frame, x=x, y=y, title=title, text_auto=True)
    path = out / f"entity_question_{len(list(out.glob('entity_question_*.html'))) + 1}.html"
    write_animated_chart(fig, path)
    return f"/outputs/runs/{run_id}/questions/{path.name}"


def answer_entity_question(question: str, source_ids: list[str] | None = None, run_id: str | None = None, output_root: str | Path = "output/runs") -> dict[str, Any]:
    q = _norm(question)
    if not q:
        raise ValueError("Please enter an entity question.")
    frames, names = _load_sources(source_ids)
    if len(frames) < 2:
        raise ValueError("Entity-aware questions need at least two connected registered sources.")
    rel, model = _relationship(frames, names)
    ls, rs = rel["left_source_id"], rel["right_source_id"]
    lk, rk = rel["left_key"], rel["right_key"]
    left, right = frames[ls].copy(), frames[rs].copy()
    # Normalize relationship to child(FK) -> parent(PK).
    if str(rk).lower() == "id" and str(lk).lower() != "id":
        child, parent, child_key, parent_key = left, right, lk, rk
        child_name, parent_name = names[ls], names[rs]
    elif str(lk).lower() == "id" and str(rk).lower() != "id":
        child, parent, child_key, parent_key = right, left, rk, lk
        child_name, parent_name = names[rs], names[ls]
    else:
        # Fall back to detected direction.
        if rel.get("direction") == "left_to_right":
            child, parent, child_key, parent_key = left, right, lk, rk
            child_name, parent_name = names[ls], names[rs]
        else:
            child, parent, child_key, parent_key = right, left, rk, lk
            child_name, parent_name = names[rs], names[ls]

    child_key = str(child_key); parent_key = str(parent_key)
    if child_key not in child.columns or parent_key not in parent.columns:
        raise ValueError("The detected relationship keys are not available in the current source data.")

    joined = child.merge(parent, left_on=child_key, right_on=parent_key, how="left", suffixes=("", "_parent"))
    # Parent columns are now available; prefer requested dimension.
    dimension = _parent_dimension(parent, question)
    if dimension not in joined.columns:
        dimension = next((c for c in parent.columns if c in joined.columns and c != parent_key), parent_key)

    wants_top = any(x in q for x in ("top", "most", "highest", "best", "who created", "who has"))
    wants_threshold = "more than" in q or "greater than" in q or "at least" in q
    m = re.search(r"(?:top|first)\s+(\d+)", q)
    limit = int(m.group(1)) if m else 10
    threshold = None
    if wants_threshold:
        m2 = re.search(r"(?:more than|greater than|at least)\s+(\d+)", q)
        if m2: threshold = int(m2.group(1))

    # Entity activity = child-row count by parent dimension.
    counts = joined.groupby(dimension, dropna=False).size().reset_index(name="activity_count")
    counts[dimension] = counts[dimension].fillna("Unknown").astype(str)
    if threshold is not None:
        filtered = counts[counts["activity_count"] >= threshold if "at least" in q else counts["activity_count"] > threshold]
        filtered = filtered.sort_values("activity_count", ascending=False)
        if filtered.empty:
            answer = f"No {parent_name} entities matched the requested threshold."
        else:
            answer = f"{len(filtered)} {parent_name} entities matched the activity threshold. Top result: {filtered.iloc[0][dimension]} with {int(filtered.iloc[0]['activity_count'])} {child_name} records."
        result_frame = filtered.head(limit)
        intent = "entity_threshold"
    else:
        counts = counts.sort_values("activity_count", ascending=False)
        result_frame = counts.head(limit if wants_top else 10)
        if result_frame.empty:
            raise ValueError("No entity activity could be calculated from the connected sources.")
        first = result_frame.iloc[0]
        answer = f"{first[dimension]} has the most {child_name} activity with {int(first['activity_count'])} records."
        if len(result_frame) > 1:
            answer += " Top results: " + ", ".join(f"{r[dimension]}={int(r['activity_count'])}" for _, r in result_frame.head(5).iterrows()) + "."
        intent = "entity_ranking"

    chart = _chart(result_frame, dimension, "activity_count", f"{child_name} activity by {dimension}", Path(output_root), run_id)
    return {
        "question": question,
        "intent": intent,
        "answer": answer,
        "grounded": True,
        "entity_context": {
            "child_entity": child_name,
            "parent_entity": parent_name,
            "foreign_key": child_key,
            "primary_key": parent_key,
            "dimension": dimension,
            "relationship_confidence": rel.get("confidence"),
            "relationship": rel.get("relationship"),
        },
        "evidence": result_frame.to_dict("records"),
        "chart": {"url": chart, "type": "bar", "title": f"{child_name} activity by {dimension}"} if chart else None,
        "note": "Entity activity is computed from observed connected records; it does not imply causation.",
    }
