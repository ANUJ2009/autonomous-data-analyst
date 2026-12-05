from __future__ import annotations

from typing import Any
import pandas as pd

from app.connectors.connector_service import ConnectorService
from app.registry.source_registry import SourceRegistry
from app.semantic.semantic_engine import infer_business_semantics
from app.fusion.fusion_service import FusionService


class EntityModelService:
    """Infer lightweight business entities and evidence-backed relationships."""

    def __init__(self, db_path: str = "output/registry.db"):
        self.registry = SourceRegistry(db_path)
        self.fusion = FusionService(db_path)

    @staticmethod
    def _entity_name(source_name: str, df: pd.DataFrame) -> str:
        s = str(source_name).strip()
        if s:
            return s
        return "Entity"

    def build_model(self, source_ids: list[str] | None = None) -> dict[str, Any]:
        items = self.registry.list(100)
        if source_ids:
            wanted = set(source_ids)
            items = [x for x in items if x["source_id"] in wanted]
        if len(items) < 1:
            raise ValueError("No registered sources available for entity modeling.")
        if len(items) > 8:
            raise ValueError("Entity modeling supports at most 8 sources at a time.")

        frames: dict[str, pd.DataFrame] = {}
        names: dict[str, str] = {}
        entities: list[dict[str, Any]] = []
        for item in items:
            if not item["enabled"]:
                continue
            df, loaded_name = ConnectorService.load(item["config"])
            if df.empty:
                continue
            frames[item["source_id"]] = df
            names[item["source_id"]] = item["name"] or loaded_name
            sem = infer_business_semantics(df)
            ids = [c["column"] for c in sem["column_semantics"] if c["business_role"] == "identifier"]
            primary = [c for c in ids if str(c).lower() == "id"]
            key = primary[0] if primary else (ids[0] if ids else None)
            entities.append({
                "entity_id": f"ent_{item['source_id']}",
                "source_id": item["source_id"],
                "name": self._entity_name(item["name"], df),
                "rows": int(len(df)),
                "attributes": [str(c) for c in df.columns],
                "primary_key": key,
                "identifier_candidates": ids,
                "semantic_roles": sem["summary"],
            })

        relationships: list[dict[str, Any]] = []
        ids = list(frames)
        for i, left_id in enumerate(ids):
            for right_id in ids[i + 1:]:
                candidates = self.fusion.infer_candidates(frames[left_id], frames[right_id], names[left_id], names[right_id])
                for cand in candidates[:8]:
                    lk, rk = cand["left_key"], cand["right_key"]
                    validation = self.fusion.validate_join(
                        frames[left_id], frames[right_id],
                        __import__("app.fusion.fusion_service", fromlist=["JoinSpec"]).JoinSpec(left_id, right_id, lk, rk, "left"),
                    )
                    score = float(cand["score"])
                    # A generic id↔id match is never sufficient evidence for an entity relationship.
                    # Many APIs expose an `id` field on every resource; identical names alone do
                    # not imply a foreign-key relationship. Explicit FK aliases such as userId→id
                    # are handled below.
                    if str(lk).lower() == "id" and str(rk).lower() == "id":
                        continue
                    # Foreign-key aliases (userId/customerId/etc.) are stronger than generic id↔id.
                    if str(lk).lower() != "id" or str(rk).lower() != "id":
                        score += 0.03
                    if validation["overlap_keys"] == 0:
                        score -= 0.30
                    score = max(0.0, min(1.0, score))
                    if score < 0.65:
                        continue
                    left_pk = next((e["primary_key"] for e in entities if e["source_id"] == left_id), None)
                    right_pk = next((e["primary_key"] for e in entities if e["source_id"] == right_id), None)
                    if lk == right_pk and rk == left_pk:
                        direction = "right_to_left"
                    elif lk == left_pk and rk != right_pk:
                        direction = "right_to_left"
                    elif rk == right_pk and lk != left_pk:
                        direction = "left_to_right"
                    else:
                        direction = "undirected"
                    relationships.append({
                        "left_source_id": left_id,
                        "right_source_id": right_id,
                        "left_entity": names[left_id],
                        "right_entity": names[right_id],
                        "left_key": lk,
                        "right_key": rk,
                        "confidence": round(score, 2),
                        "relationship": validation["relationship"],
                        "direction": direction,
                        "overlap_keys": validation["overlap_keys"],
                        "unmatched_left_keys": validation["unmatched_left_keys"],
                        "unmatched_right_keys": validation["unmatched_right_keys"],
                        "evidence": cand["reason"],
                    })
        relationships.sort(key=lambda x: (-x["confidence"], x["left_entity"], x["right_entity"], x["left_key"]))
        strong = relationships[:40]
        return {
            "version": "1.0",
            "entities": entities,
            "relationships": strong,
            "summary": {
                "entities": len(entities),
                "relationships": len(strong),
                "strong_relationships": sum(1 for r in strong if r["confidence"] >= 0.9),
                "orphan_entities": [e["name"] for e in entities if not any(r["left_source_id"] == e["source_id"] or r["right_source_id"] == e["source_id"] for r in strong)],
            },
        }
