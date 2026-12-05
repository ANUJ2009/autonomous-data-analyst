from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Protocol


class LLMProvider(Protocol):
    def generate(self, context: dict[str, Any]) -> dict[str, Any]:
        ...


@dataclass
class LLMConfig:
    provider: str = "mock"
    model: str = "gpt-5.6-luna"
    temperature: float = 0.2


SYSTEM_INSTRUCTIONS = """
You are the Insight Narrator for an autonomous data-analysis platform.

You receive VERIFIED analytical evidence produced by deterministic Python tools.

Rules:
1. Use only the supplied evidence.
2. Never invent numbers, categories, dates, or trends.
3. Correlation is association, not causation.
4. Observational regression is predictive association, not causal proof.
5. Separate facts from hypotheses.
6. Recommendations must be tied to evidence.
7. If evidence is insufficient, say so.
8. Keep the language concise and business-friendly.

Return valid JSON with exactly these top-level keys:
summary, key_insights, recommendations, caveats.

key_insights must be a list of objects with:
title, severity, explanation, evidence_refs.

recommendations must be a list of objects with:
priority, action, rationale, evidence_refs.

caveats must be a list of strings.
"""


def _extract_response_text(response: Any) -> str:
    text = getattr(response, "output_text", None)

    if text:
        return text

    # Defensive fallback for SDK response shapes.
    output = getattr(response, "output", None) or []

    chunks = []

    for item in output:
        content = getattr(item, "content", None) or []

        for block in content:
            block_text = getattr(block, "text", None)

            if block_text:
                chunks.append(block_text)

    if chunks:
        return "\n".join(chunks)

    raise ValueError("LLM response did not contain text output.")


def _parse_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()

    if cleaned.startswith("```"):
        lines = cleaned.splitlines()

        if lines and lines[0].startswith("```"):
            lines = lines[1:]

        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]

        cleaned = "\n".join(lines).strip()

        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].lstrip()

    data = json.loads(cleaned)

    if not isinstance(data, dict):
        raise ValueError("LLM output must be a JSON object.")

    required = {
        "summary",
        "key_insights",
        "recommendations",
        "caveats",
    }

    missing = required - set(data)

    if missing:
        raise ValueError(
            f"LLM output missing required keys: {sorted(missing)}"
        )

    if not isinstance(data["key_insights"], list):
        raise ValueError("key_insights must be a list.")

    if not isinstance(data["recommendations"], list):
        raise ValueError("recommendations must be a list.")

    if not isinstance(data["caveats"], list):
        raise ValueError("caveats must be a list.")

    return data


class MockLLMProvider:
    """Offline provider used for tests and development."""

    def generate(self, context: dict[str, Any]) -> dict[str, Any]:
        deterministic = context.get("deterministic_report", {})

        insights = []

        for item in deterministic.get("key_insights", [])[:5]:
            insights.append({
                "title": item.get("title", "Finding"),
                "severity": item.get("severity", "neutral"),
                "explanation": item.get("message", ""),
                "evidence_refs": [
                    f"task:{item.get('evidence', {}).get('source_task_id', 'unknown')}"
                ],
            })

        recommendations = []

        for item in deterministic.get("recommendations", [])[:5]:
            recommendations.append({
                "priority": item.get("priority", "medium"),
                "action": item.get("action", ""),
                "rationale": (
                    "Generated from the verified deterministic evidence."
                ),
                "evidence_refs": [
                    item.get("based_on", "deterministic evidence")
                ],
            })

        return {
            "summary": (
                f"Analysis produced {len(insights)} key findings "
                f"and {len(recommendations)} evidence-based recommendations."
            ),
            "key_insights": insights,
            "recommendations": recommendations,
            "caveats": [
                "This is the offline mock provider.",
                "Statistical associations do not establish causation.",
            ],
        }


class OpenAIProvider:
    """OpenAI Responses API adapter."""

    def __init__(
        self,
        model: str = "gpt-5.6-luna",
    ):
        self.model = model

        api_key = os.getenv("OPENAI_API_KEY")

        if not api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is not set. "
                "Set it before using the OpenAI provider."
            )

        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError(
                "The openai package is not installed. "
                "Run: pip install -r requirements.txt"
            ) from exc

        self.client = OpenAI(api_key=api_key)

    def generate(self, context: dict[str, Any]) -> dict[str, Any]:
        payload = json.dumps(
            context,
            ensure_ascii=False,
            indent=2,
            default=str,
        )

        response = self.client.responses.create(
            model=self.model,
            instructions=SYSTEM_INSTRUCTIONS,
            input=(
                "Here is the verified analysis context. "
                "Return JSON only.\n\n"
                f"{payload}"
            ),
        )

        text = _extract_response_text(response)

        return _parse_json(text)


def build_provider(config: LLMConfig) -> LLMProvider:
    provider = config.provider.lower().strip()

    if provider == "mock":
        return MockLLMProvider()

    if provider == "openai":
        return OpenAIProvider(model=config.model)

    raise ValueError(
        f"Unsupported LLM provider: {config.provider}"
    )


def build_llm_context(
    deterministic_report: dict[str, Any],
) -> dict[str, Any]:
    """
    Keep the LLM input small and grounded.

    The deterministic engine remains the source of truth.
    """
    return {
        "dataset": deterministic_report.get("dataset", {}),
        "summary": deterministic_report.get("summary", {}),
        "key_insights": deterministic_report.get(
            "key_insights",
            [],
        )[:10],
        "recommendations": deterministic_report.get(
            "recommendations",
            [],
        )[:8],
        "evidence_index": deterministic_report.get(
            "evidence_index",
            {},
        ),
        "deterministic_report": deterministic_report,
    }


def generate_llm_report(
    deterministic_report: dict[str, Any],
    config: LLMConfig | None = None,
) -> dict[str, Any]:
    config = config or LLMConfig()

    context = build_llm_context(
        deterministic_report
    )

    provider = build_provider(config)

    narrative = provider.generate(context)

    return {
        "report_version": "1.0",
        "provider": config.provider,
        "model": config.model,
        "grounded": True,
        "deterministic_source": deterministic_report,
        "narrative": narrative,
    }
