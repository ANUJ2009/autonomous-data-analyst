from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

import pandas as pd

from app.connectors.connector_service import ConnectorService
from app.registry.source_registry import SourceRegistry
from app.services.analysis_service import run_full_analysis
from app.fusion.join_guardrails import JoinGuardrailEngine


@dataclass
class JoinSpec:
    left_source_id: str
    right_source_id: str
    left_key: str
    right_key: str
    how: str = "left"


class FusionService:
    """Load registered sources, infer safe join candidates, validate joins, and analyze fused data."""

    ALLOWED_HOW = {"inner", "left", "right", "outer"}

    def __init__(self, db_path: str = "output/registry.db"):
        self.registry = SourceRegistry(db_path)

    def load_source(self, source_id: str) -> tuple[pd.DataFrame, str]:
        item = self.registry.get(source_id)
        if not item:
            raise ValueError(f"Source not found: {source_id}")
        if not item["enabled"]:
            raise ValueError(f"Source is disabled: {source_id}")
        return ConnectorService.load(item["config"])

    @staticmethod
    def _norm(value: str) -> str:
        raw = str(value).strip()
        raw = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", raw)
        s = re.sub(r"[^a-z0-9]+", "_", raw.lower())
        return re.sub(r"_+", "_", s).strip("_")

    @classmethod
    def _aliases(cls, column: str, source_name: str = "") -> set[str]:
        n = cls._norm(column)
        aliases = {n}
        compact = n.replace("_", "")
        aliases.add(compact)
        if n == "id":
            # Use the most specific meaningful source-name token.  Public APIs often
            # have names like "JSONPlaceholder Users"; taking the first token would
            # produce "jsonplaceholder_id" and miss the real userId -> id FK.
            tokens = [t for t in cls._norm(source_name).split("_") if t]
            generic = {"jsonplaceholder", "api", "data", "source", "dataset", "table", "view", "csv", "json", "xlsx", "xls", "parquet", "file"}
            meaningful = [t for t in tokens if t not in generic]
            base = meaningful[-1] if meaningful else (tokens[-1] if tokens else "")
            if base:
                singular = base[:-1] if base.endswith("s") and len(base) > 2 else base
                aliases.update({f"{base}_id", f"{base}id", base, f"{singular}_id", singular})
        if n.endswith("_id"):
            base = n[:-3].rstrip("_")
            aliases.update({base, base + "id"})
        if n.endswith("id") and n != "id":
            base = n[:-2].rstrip("_")
            aliases.update({base, f"{base}_id"})
        return aliases

    @classmethod
    def infer_candidates(cls, left_df: pd.DataFrame, right_df: pd.DataFrame, left_name: str, right_name: str) -> list[dict[str, Any]]:
        candidates: list[dict[str, Any]] = []
        right_alias = {c: cls._aliases(c, right_name) for c in right_df.columns}
        for lc in left_df.columns:
            la = cls._aliases(lc, left_name)
            for rc in right_df.columns:
                ra = right_alias[rc]
                score = 0
                reason = ""
                if cls._norm(lc) == cls._norm(rc):
                    score, reason = 1.0, "same normalized column name"
                elif la & ra:
                    score, reason = 0.92, "compatible identifier aliases"
                if score:
                    compatible = pd.api.types.is_numeric_dtype(left_df[lc]) == pd.api.types.is_numeric_dtype(right_df[rc])
                    if not compatible and not (pd.api.types.is_string_dtype(left_df[lc]) and pd.api.types.is_string_dtype(right_df[rc])):
                        score -= 0.15
                    candidates.append({"left_key": str(lc), "right_key": str(rc), "score": round(score, 2), "reason": reason,
                                       "left_unique": int(left_df[lc].nunique(dropna=False)), "right_unique": int(right_df[rc].nunique(dropna=False))})
        # Prefer explicit identifier aliases (e.g. userId→id) over generic id↔id.
        # Generic id↔id is retained as a low-priority diagnostic candidate for raw fusion
        # inspection, but higher-level relationship/entity layers reject it.
        return sorted(candidates, key=lambda x: (
            -(1 if str(x["left_key"]).lower() != "id" or str(x["right_key"]).lower() != "id" else 0),
            -x["score"], x["left_key"], x["right_key"]
        ))

    def profile(self, source_ids: list[str]) -> dict[str, Any]:
        if len(source_ids) < 2:
            raise ValueError("Select at least two registered sources for fusion.")
        if len(source_ids) > 8:
            raise ValueError("Fusion supports at most 8 sources per operation.")
        sources = []
        frames: dict[str, pd.DataFrame] = {}
        names: dict[str, str] = {}
        for sid in source_ids:
            df, name = self.load_source(sid)
            if df.empty:
                raise ValueError(f"Source has no rows: {sid}")
            frames[sid] = df
            names[sid] = name
            sources.append({"source_id": sid, "name": name, "rows": int(len(df)), "columns": [str(c) for c in df.columns]})
        pairs = []
        for i, left_id in enumerate(source_ids):
            for right_id in source_ids[i + 1:]:
                cand = self.infer_candidates(frames[left_id], frames[right_id], names[left_id], names[right_id])
                pairs.append({"left_source_id": left_id, "right_source_id": right_id, "candidates": cand[:12]})
        return {"sources": sources, "join_candidates": pairs}

    def validate_join(self, left: pd.DataFrame, right: pd.DataFrame, spec: JoinSpec) -> dict[str, Any]:
        if spec.how not in self.ALLOWED_HOW:
            raise ValueError(f"Unsupported join type: {spec.how}")
        if spec.left_key not in left.columns:
            raise ValueError(f"Left join key not found: {spec.left_key}")
        if spec.right_key not in right.columns:
            raise ValueError(f"Right join key not found: {spec.right_key}")
        lk, rk = left[spec.left_key], right[spec.right_key]
        left_unique = not lk.duplicated().any()
        right_unique = not rk.duplicated().any()
        right_keys = set(rk.dropna().tolist())
        left_keys = set(lk.dropna().tolist())
        unmatched_left = len(left_keys - right_keys)
        unmatched_right = len(right_keys - left_keys)
        overlap = len(left_keys & right_keys)
        return {
            "left_rows": int(len(left)), "right_rows": int(len(right)),
            "left_unique": left_unique, "right_unique": right_unique,
            "left_unique_keys": int(lk.nunique(dropna=True)), "right_unique_keys": int(rk.nunique(dropna=True)),
            "overlap_keys": int(overlap), "unmatched_left_keys": int(unmatched_left), "unmatched_right_keys": int(unmatched_right),
            "relationship": "one-to-one" if left_unique and right_unique else "one-to-many" if left_unique else "many-to-one" if right_unique else "many-to-many",
        }

    def preview(self, source_ids: list[str], joins: list[dict[str, Any]]) -> dict[str, Any]:
        # The execution layer keeps the dataframe internally for validation, but
        # it must never be returned through FastAPI because pandas DataFrame is
        # not JSON serializable.  Return only the API-safe preview payload.
        result = self._execute(source_ids, joins, preview=True)
        result.pop("dataframe", None)
        return result

    def analyze(self, source_ids: list[str], joins: list[dict[str, Any]], name: str | None = None, approve_risky_join: bool = False) -> dict[str, Any]:
        preview_result = self._execute(source_ids, joins, preview=True)
        risky = [s.get("guardrail", {}) for s in preview_result.get("steps", []) if s.get("guardrail", {}).get("requires_approval")]
        if risky and not approve_risky_join:
            raise ValueError("Risky join requires explicit approval. Preview the join, verify the grain, then approve execution.")
        result = self._execute(source_ids, joins, preview=False)
        df = result.pop("dataframe")
        if df.empty:
            raise ValueError("Joined dataset has no rows.")
        filename = name or f"fused_{uuid4().hex[:8]}.csv"
        analysis = run_full_analysis(df, run_id=uuid4().hex[:10], filename=filename)
        analysis["fusion"] = {k: v for k, v in result.items() if k != "dataframe"}
        return analysis

    def _execute(self, source_ids: list[str], joins: list[dict[str, Any]], preview: bool) -> dict[str, Any]:
        if not source_ids or len(source_ids) < 2:
            raise ValueError("At least two sources are required.")
        if not joins:
            raise ValueError("Provide at least one join specification.")
        frames = {}
        names = {}
        for sid in source_ids:
            frames[sid], names[sid] = self.load_source(sid)
        current_id = source_ids[0]
        current = frames[current_id].copy()
        steps = []
        used = {current_id}
        for raw in joins:
            left_id = raw.get("left_source_id") or current_id
            right_id = raw.get("right_source_id")
            if not right_id:
                raise ValueError("Each join needs right_source_id.")
            if left_id not in frames or right_id not in frames:
                raise ValueError("Join references an unselected source.")
            if left_id != current_id:
                raise ValueError("Join order must chain from the current fused dataset.")
            spec = JoinSpec(left_id, right_id, str(raw.get("left_key", "")), str(raw.get("right_key", "")), str(raw.get("how", "left")).lower())
            validation = self.validate_join(current, frames[right_id], spec)
            right = frames[right_id]
            overlap_cols = [c for c in right.columns if c != spec.right_key and c in current.columns]
            rename_map = {c: f"{names[right_id]}__{c}" for c in overlap_cols}
            right = right.rename(columns=rename_map)
            right_key = spec.right_key
            if right_key in rename_map:
                right_key = rename_map[right_key]
            before = len(current)
            current = current.merge(right, left_on=spec.left_key, right_on=right_key, how=spec.how, suffixes=("", "__dup"))
            guardrail = JoinGuardrailEngine.evaluate(validation, len(current))
            steps.append({"left_source_id": left_id, "right_source_id": right_id, "left_key": spec.left_key, "right_key": spec.right_key,
                          "how": spec.how, "validation": validation, "guardrail": guardrail, "rows_before": int(before), "rows_after": int(len(current)),
                          "columns_after": int(len(current.columns))})
            used.add(right_id)
        if preview:
            sample = current.head(10).where(pd.notna(current.head(10)), None).to_dict(orient="records")
            return {"rows": int(len(current)), "columns": int(len(current.columns)), "column_names": [str(c) for c in current.columns],
                    "steps": steps, "sample": sample, "dataframe": current}
        return {"rows": int(len(current)), "columns": int(len(current.columns)), "column_names": [str(c) for c in current.columns],
                "steps": steps, "dataframe": current}
