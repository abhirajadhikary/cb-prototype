"""
The single entrypoint the whole system funnels through:

    run_query(user_query: str) -> dict

Internally this handles LLM intent inference, parallel multi-provider
search, normalization/dedup, review, ranking, final-answer generation, and
optional vector-store persistence -- all under one logical "API call" from
the CLI's perspective, per the spec's "One API Call Constraint".
"""
from __future__ import annotations

import asyncio
import time

from app.agents import ranking_agent, response_agent, review_agent
from app.config import settings
from app.orchestrator.engine import LLMEngine
from app.orchestrator.schemas import FinalAnswer, RunQueryResponse
from app.search.base import RawResult, SearchProvider
from app.search.dedupe import dedupe
from app.search.exa import ExaProvider
from app.search.normalizer import normalize_all
from app.search.serp import SerpProvider
from app.search.tinyfish import TinyfishProvider
from app.utils.cache import QueryCache
from app.utils.logging import log
from app.vectorstore.faiss_store import VectorStore

_engine = LLMEngine()
_cache = QueryCache(settings.cache_path, ttl_s=settings.cache_ttl_s, enabled=settings.cache_enabled)
_vector_store: VectorStore | None = None


def _get_vector_store() -> VectorStore:
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStore()
    return _vector_store


def _build_providers() -> list[SearchProvider]:
    return [
        TinyfishProvider(settings.tinyfish_api_key),
        ExaProvider(settings.exa_api_key),
        SerpProvider(settings.serp_api_key),
    ]


async def _search_all_providers(providers: list[SearchProvider], queries: list[str], limit: int, errors: list[str]):
    """Fan out every (provider x query-variant) combination concurrently.
    Each provider call is already exception-isolated internally (returns []
    on failure); we additionally collect a human-readable error summary
    here for the response's `errors` field."""

    async def _run(provider: SearchProvider, q: str) -> tuple[str, list[RawResult]]:
        try:
            results = await provider.search(q, limit)
            return provider.name, results
        except Exception as exc:  # belt-and-braces; provider.search() already isolates
            errors.append(f"{provider.name}: {exc!r}")
            return provider.name, []

    tasks = [_run(p, q) for p in providers for q in queries]
    results_by_provider: dict[str, list[RawResult]] = {p.name: [] for p in providers}

    for name, items in await asyncio.gather(*tasks):
        results_by_provider[name].extend(items)

    for provider in providers:
        if not provider.is_configured:
            errors.append(f"{provider.name}: no API key configured, provider skipped")

    return results_by_provider


async def run_query(user_query: str, use_cache: bool = True, store_in_vector_db: bool | None = None) -> dict:
    start = time.perf_counter()
    errors: list[str] = []

    if use_cache:
        cached = _cache.get(user_query)
        if cached is not None:
            log.info("run_query: cache hit")
            return cached

    # 1. Understand the query.
    intent = await _engine.infer_intent(user_query)

    # 2. Formulate query variants and fan out to all providers in parallel.
    variants = await _engine.query_variants(user_query, settings.query_variant_count)
    providers = _build_providers()
    raw_by_source = await _search_all_providers(providers, variants, settings.max_results_per_provider, errors)

    # 3. Normalize + dedupe.
    normalized = normalize_all(raw_by_source)
    deduped = dedupe(normalized)

    # 4. Review agent.
    reviewed = await review_agent.review(_engine, deduped, intent)

    # 5. Ranking agent.
    ranked = ranking_agent.rank(reviewed, intent)

    # 6. Final response generator.
    final_answer: FinalAnswer = await response_agent.generate(_engine, user_query, intent, ranked)

    # 7. Vector storage (optional, on by default).
    should_store = settings.vector_store_enabled if store_in_vector_db is None else store_in_vector_db
    stored = False
    if should_store:
        try:
            store = _get_vector_store()
            store.add(user_query, metadata={"kind": "query", "intent": intent.model_dump()})
            for r in reviewed:
                store.add(f"{r.title} {r.snippet}", metadata={"kind": "result", "source": r.source, "url": r.url})
            store.add(final_answer.summary, metadata={"kind": "final_summary", "query": user_query})
            store.save()
            stored = True
        except Exception as exc:
            errors.append(f"vectorstore: {exc!r}")
            log.error(f"vectorstore persistence failed: {exc!r}")

    latency_ms = (time.perf_counter() - start) * 1000.0

    response = RunQueryResponse(
        query=user_query,
        intent=intent.intent,
        search_sources=[p.name for p in providers],
        reviewed_results=reviewed,
        ranked_results=ranked,
        final_answer=final_answer,
        stored_in_vector_db=stored,
        latency_ms=round(latency_ms, 2),
        errors=errors,
    )

    result_dict = response.model_dump()
    if use_cache:
        _cache.set(user_query, result_dict)
    return result_dict
