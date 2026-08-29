"""
Final Response Generator.

Produces the structured, parseable final answer -- summary, top
recommendations, reasoning, and a confidence score -- by delegating the
narrative bits to the LLM engine (with a deterministic fallback baked into
the engine itself) while keeping the *data* (recommendations list) fully
deterministic and drawn straight from the ranking agent's output.
"""
from __future__ import annotations

from app.config import settings
from app.orchestrator.engine import LLMEngine
from app.orchestrator.schemas import FinalAnswer, QueryIntent, RankedResult


async def generate(
    engine: LLMEngine, query: str, intent: QueryIntent, ranked: list[RankedResult]
) -> FinalAnswer:
    top_n = ranked[: settings.top_n_recommendations]

    payload_items = [
        {
            "title": r.title,
            "url": r.url,
            "price": r.price,
            "currency": r.currency,
            "final_score": r.final_score,
            "source": r.source,
        }
        for r in top_n
    ]

    data = await engine.final_answer(query, intent, payload_items)

    return FinalAnswer(
        summary=str(data.get("summary", "")).strip() or _fallback_summary(query, top_n),
        recommendations=top_n,
        reasoning=list(data.get("reasoning", [])) or ["Ranked by weighted relevance, budget fit, and trust."],
        confidence=float(data.get("confidence", 0.0) or 0.0),
    )


def _fallback_summary(query: str, top_n: list[RankedResult]) -> str:
    if not top_n:
        return f"No confident results found for '{query}'."
    names = ", ".join(r.title for r in top_n[:3])
    return f"Top matches for '{query}': {names}."
