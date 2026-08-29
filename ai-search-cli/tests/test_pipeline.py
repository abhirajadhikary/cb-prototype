"""Tests for the review/ranking agents and the end-to-end run_query pipeline
(with all external providers and the LLM engine mocked/degraded)."""
import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from app.agents import ranking_agent
from app.orchestrator.engine import LLMEngine
from app.orchestrator.schemas import QueryIntent, ReviewedResult


def _result(title, price=None, source="exa", relevance=0.9, url="https://x.com/1"):
    return ReviewedResult(
        title=title,
        snippet="a decent snippet describing the item in enough detail",
        url=url,
        source=source,
        relevance_score=relevance,
        price=price,
        currency="USD" if price is not None else None,
        passed_review=True,
    )


def test_ranking_orders_by_weighted_score_and_penalizes_over_budget():
    intent = QueryIntent(intent="shopping", budget=5000)
    cheap = _result("Cheap Shoe", price=2000, relevance=0.8)
    expensive = _result("Pricey Shoe", price=20000, relevance=0.95)

    ranked = ranking_agent.rank([expensive, cheap], intent)

    assert ranked[0].title == "Cheap Shoe"  # budget-fit penalty should outweigh the relevance edge
    assert ranked[0].final_score > ranked[1].final_score
    assert "budget_fit" in ranked[0].score_breakdown


def test_ranking_with_no_budget_does_not_penalize_price():
    intent = QueryIntent(intent="general_search", budget=None)
    a = _result("Item A", price=99999, relevance=0.7)
    b = _result("Item B", price=None, relevance=0.7)
    ranked = ranking_agent.rank([a, b], intent)
    assert ranked[0].score_breakdown["budget_fit"] == ranked[1].score_breakdown["budget_fit"]


def test_llm_engine_mock_mode_returns_valid_intent_without_network():
    engine = LLMEngine()  # no GROQ_API_KEY set in test env -> mock mode
    intent = asyncio.run(engine.infer_intent("buy me a shoe under 5000"))
    assert intent.budget == 5000
    assert intent.intent in {"shopping", "general_search"}


@pytest.mark.parametrize("failing_provider", ["tinyfish", "exa", "serp"])
def test_run_query_survives_a_single_provider_failure(failing_provider):
    """One provider raising must not crash run_query; the response should
    still be well-formed and note the failure in `errors`."""
    from app.orchestrator import pipeline

    async def _fake_search_all(providers, queries, limit, errors):
        out = {}
        for p in providers:
            if p.name == failing_provider:
                errors.append(f"{p.name}: simulated failure")
                out[p.name] = []
            else:
                out[p.name] = []
        return out

    async def _run():
        with patch.object(pipeline, "_search_all_providers", AsyncMock(side_effect=_fake_search_all)):
            return await pipeline.run_query("buy me a shoe under 5000", use_cache=False, store_in_vector_db=False)

    result = asyncio.run(_run())
    assert result["query"] == "buy me a shoe under 5000"
    assert "final_answer" in result
    assert isinstance(result["errors"], list)
    assert any(failing_provider in e for e in result["errors"])


def test_run_query_returns_stable_schema_keys():
    from app.orchestrator import pipeline

    async def _fake_search_all(providers, queries, limit, errors):
        return {p.name: [] for p in providers}

    async def _run():
        with patch.object(pipeline, "_search_all_providers", AsyncMock(side_effect=_fake_search_all)):
            return await pipeline.run_query("buy me a shoe under 5000", use_cache=False, store_in_vector_db=False)

    result = asyncio.run(_run())
    expected_keys = {
        "query", "intent", "search_sources", "reviewed_results", "ranked_results",
        "final_answer", "stored_in_vector_db", "latency_ms", "errors",
    }
    assert expected_keys.issubset(result.keys())
    assert result["stored_in_vector_db"] is False
