from __future__ import annotations

from typing import Any

import pandas as pd

from app.connectors.connector_service import ConnectorService
from app.fusion.fusion_service import FusionService
from app.registry.source_registry import SourceRegistry
from app.semantic.semantic_engine import infer_business_semantics


class RelationshipService:
    """Build a persistent-source relationship graph with semantic metadata.

    The graph is deterministic and evidence-based: edges come from compatible
    key candidates and include overlap/cardinality validation. Semantic roles
    are inferred independently for every source column.
    """

    def __init__(self, db_path: str = "output/registry.db"):
        self.registry = SourceRegistry(db_path)
        self.fusion = FusionService(db_path)

    def build_graph(self, source_ids: list[str] | None = None) -> dict[str, Any]:
        items = self.registry.list(100)
        if source_ids:
            wanted = set(source_ids)
            items = [x for x in items if x["source_id"] in wanted]
        if len(items) < 1:
            raise ValueError("No registered sources available for relationship analysis.")
        if len(items) > 8:
            raise ValueError("Relationship graph supports at most 8 sources at a time.")

        frames: dict[str, pd.DataFrame] = {}
        names: dict[str, str] = {}
        nodes: list[dict[str, Any]] = []
        for item in items:
            if not item["enabled"]:
                continue
            df, source_name = ConnectorService.load(item["config"])
            if df.empty:
                continue
            frames[item["source_id"]] = df
            names[item["source_id"]] = source_name
            semantic = infer_business_semantics(df)
            columns = []
            for c in semantic["column_semantics"]:
                columns.append({
                    "column": c["column"],
                    "role": c["business_role"],
                    "confidence": c["confidence"],
                    "dtype": c["dtype"],
                    "unique_values": c["unique_values"],
                })
            nodes.append({
                "source_id": item["source_id"],
                "name": item["name"],
                "connector_type": item["type"],
                "rows": int(len(df)),
                "columns": int(len(df.columns)),
                "column_semantics": columns,
                "role_summary": semantic["summary"],
            })

        if len(frames) < 1:
            raise ValueError("No enabled sources with data were available.")

        edges: list[dict[str, Any]] = []
        ids = list(frames)
        for i, left_id in enumerate(ids):
            for right_id in ids[i + 1:]:
                candidates = self.fusion.infer_candidates(
                    frames[left_id], frames[right_id], names[left_id], names[right_id]
                )
                for candidate in candidates[:5]:
                    lk, rk = candidate["left_key"], candidate["right_key"]
                    # Validate against the real frames to expose overlap and cardinality.
                    from app.fusion.fusion_service import JoinSpec
                    validation = self.fusion.validate_join(
                        frames[left_id], frames[right_id],
                        JoinSpec(left_id, right_id, lk, rk, "left"),
                    )
                    strength = float(candidate["score"])
                    # Reject generic id↔id matches entirely. Identical generic primary-key
                    # names are common across unrelated APIs and are not relationship evidence.
                    # Explicit foreign-key aliases such as userId→id remain eligible.
                    if str(lk).lower() == "id" and str(rk).lower() == "id":
                        continue
                    else:
                        strength += 0.03
                    if validation["overlap_keys"] == 0:
                        strength = max(0.0, strength - 0.25)
                    elif validation["unmatched_left_keys"] == 0 and validation["unmatched_right_keys"] == 0:
                        strength = min(1.0, strength + 0.03)
                    strength = max(0.0, min(1.0, strength))
                    edges.append({
                        "left_source_id": left_id,
                        "right_source_id": right_id,
                        "left_name": names[left_id],
                        "right_name": names[right_id],
                        "left_key": lk,
                        "right_key": rk,
                        "confidence": round(strength, 2),
                        "reason": candidate["reason"],
                        "relationship": validation["relationship"],
                        "overlap_keys": validation["overlap_keys"],
                        "unmatched_left_keys": validation["unmatched_left_keys"],
                        "unmatched_right_keys": validation["unmatched_right_keys"],
                        "left_unique": validation["left_unique"],
                        "right_unique": validation["right_unique"],
                    })

        edges.sort(key=lambda x: (-x["confidence"], x["left_name"], x["right_name"], x["left_key"]))
        # Keep graph readable: only strong edges are rendered by default.
        strong = [e for e in edges if e["confidence"] >= 0.65]
        return {
            "version": "1.0",
            "nodes": nodes,
            "edges": strong[:40],
            "all_candidate_count": len(edges),
            "summary": {
                "sources": len(nodes),
                "relationships": len(strong[:40]),
                "strong_relationships": sum(1 for e in strong if e["confidence"] >= 0.9),
                "orphan_sources": [n["name"] for n in nodes if not any(e["left_source_id"] == n["source_id"] or e["right_source_id"] == n["source_id"] for e in strong)],
            },
        }
