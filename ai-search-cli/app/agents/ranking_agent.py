"""
Ranking Agent.

Applies the weighted scoring scheme from the spec:
  semantic match: 35%, budget fit: 25%, source reliability: 15%,
  freshness: 15%, metadata completeness: 10%.

"Freshness" and "source reliability" are approximated heuristically since
raw provider payloads rarely carry a reliable timestamp/trust score --
this keeps ranking deterministic, fast (no extra LLM call), and
explainable, per spec.
"""
from __future__ import annotations

from app.orchestrator.schemas import QueryIntent, RankedResult, ReviewedResult

WEIGHTS = {
    "semantic_match": 0.35,
    "budget_fit": 0.25,
    "source_reliability": 0.15,
    "freshness": 0.15,
    "metadata_completeness": 0.10,
}

SOURCE_TRUST = {"exa": 0.85, "serp": 0.8, "tinyfish": 0.75}


def _budget_fit_score(price: float | None, budget: float | None) -> float:
    if budget is None:
        return 0.7  # neutral-positive: no constraint to violate
    if price is None:
        return 0.5  # unknown price -- can't confirm fit, mild penalty
    if price <= budget:
        # reward being close to (but under) budget slightly less than being
        # comfortably under it, without overengineering this heuristic
        return 1.0 if price >= budget * 0.5 else 0.85
    overage = (price - budget) / budget
    return max(0.0, 0.6 - overage)  # sharp penalty once over budget


def _metadata_completeness(r: ReviewedResult) -> float:
    fields = [r.title, r.snippet, r.url, r.price, r.currency, r.tags]
    present = sum(1 for f in fields if f not in (None, "", []))
    return present / len(fields)


def _freshness_score(r: ReviewedResult) -> float:
    # No reliable publish-date signal in the common schema; providers that
    # supply one in raw_payload get a small bonus, others get a neutral score.
    for key in ("published_date", "date", "published", "updated_at"):
        if r.raw_payload.get(key):
            return 0.8
    return 0.5


def rank(results: list[ReviewedResult], intent: QueryIntent) -> list[RankedResult]:
    ranked: list[RankedResult] = []

    for r in results:
        semantic = r.relevance_score
        budget = _budget_fit_score(r.price, intent.budget)
        reliability = SOURCE_TRUST.get(r.source, 0.6)
        freshness = _freshness_score(r)
        completeness = _metadata_completeness(r)

        breakdown = {
            "semantic_match": round(semantic, 3),
            "budget_fit": round(budget, 3),
            "source_reliability": round(reliability, 3),
            "freshness": round(freshness, 3),
            "metadata_completeness": round(completeness, 3),
        }
        final_score = sum(breakdown[k] * WEIGHTS[k] for k in WEIGHTS)

        explanation = (
            f"semantic={breakdown['semantic_match']}, budget_fit={breakdown['budget_fit']}, "
            f"source_reliability={breakdown['source_reliability']}, freshness={breakdown['freshness']}, "
            f"completeness={breakdown['metadata_completeness']} -> score={round(final_score, 3)}"
        )

        ranked.append(
            RankedResult(
                **r.model_dump(),
                final_score=round(final_score, 4),
                score_breakdown=breakdown,
                explanation=explanation,
            )
        )

    ranked.sort(key=lambda r: r.final_score, reverse=True)
    return ranked
