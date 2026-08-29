"""
Review Agent.

Inspects normalized search results, discards irrelevant/low-quality/
suspicious items, and enriches survivors with a short reasoning note.
Delegates the actual judgement to the LLM engine (batched -- one call for
the whole result set, not one per item, per the efficiency requirements)
and always has a heuristic fallback baked into `LLMEngine` itself.
"""
from __future__ import annotations

from app.orchestrator.engine import LLMEngine
from app.orchestrator.schemas import NormalizedResult, QueryIntent, ReviewedResult
from app.utils.logging import log

MIN_SNIPPET_LEN = 8
TRUSTED_SOURCES = {"tinyfish", "exa", "serp"}


async def review(
    engine: LLMEngine, results: list[NormalizedResult], intent: QueryIntent
) -> list[ReviewedResult]:
    if not results:
        return []

    batch_payload = [
        {
            "title": r.title,
            "snippet": r.snippet[:200],
            "price": r.price,
            "source": r.source,
        }
        for r in results
    ]

    try:
        verdicts = await engine.review_batch(intent, batch_payload)
    except Exception as exc:  # extra safety net beyond the engine's own fallback
        log.error(f"review_agent: engine.review_batch failed unexpectedly: {exc!r}")
        verdicts = [{"index": i, "passed_review": True, "review_notes": "", "flags": []} for i in range(len(results))]

    verdicts_by_index = {v.get("index", i): v for i, v in enumerate(verdicts)}

    reviewed: list[ReviewedResult] = []
    for i, r in enumerate(results):
        verdict = verdicts_by_index.get(i, {"passed_review": True, "review_notes": "", "flags": []})
        flags = list(verdict.get("flags", []))

        # Cheap deterministic sanity checks layered on top of the LLM verdict --
        # these never get overridden, since they catch structurally broken items
        # the model may not have flagged.
        if not r.url:
            flags.append("missing_url")
        if len(r.snippet) < MIN_SNIPPET_LEN:
            flags.append("thin_snippet")
        if r.source not in TRUSTED_SOURCES:
            flags.append("unknown_source")

        passed = bool(verdict.get("passed_review", True)) and "missing_url" not in flags

        reviewed.append(
            ReviewedResult(
                **r.model_dump(),
                passed_review=passed,
                review_notes=str(verdict.get("review_notes", "")),
                flags=flags,
            )
        )

    kept = [r for r in reviewed if r.passed_review]
    log.info(f"review_agent: {len(kept)}/{len(reviewed)} results passed review")
    # If everything got filtered out, fall back to keeping the raw set so the
    # user still gets *something* rather than an empty final answer.
    return kept if kept else reviewed
