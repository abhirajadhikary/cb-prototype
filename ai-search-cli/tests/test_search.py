"""Tests for normalization, dedup, and provider failure isolation."""
import asyncio

from app.orchestrator.schemas import NormalizedResult
from app.search.base import RawResult, SearchProvider
from app.search.dedupe import dedupe
from app.search.normalizer import normalize, normalize_all


def test_normalize_maps_fields_correctly():
    raw = RawResult(title=" Nice Shoe ", url="https://x.com/a", snippet="great shoe", price=49.99, currency="USD")
    result = normalize(raw, source="exa")
    assert result.title == "Nice Shoe"
    assert result.source == "exa"
    assert result.price == 49.99
    assert result.relevance_score == 0.5  # neutral default, no score_hint given


def test_normalize_all_skips_empty_items():
    raw_by_source = {"serp": [RawResult(title="", url=""), RawResult(title="Shoe", url="https://x.com/b")]}
    results = normalize_all(raw_by_source)
    assert len(results) == 1
    assert results[0].title == "Shoe"


def test_dedupe_removes_same_url_across_sources():
    results = [
        NormalizedResult(title="Shoe A", url="https://shop.com/item?utm=1", source="exa"),
        NormalizedResult(title="Shoe A", url="https://shop.com/item", source="serp"),
        NormalizedResult(title="Different Shoe", url="https://shop.com/other", source="tinyfish"),
    ]
    # normalize_url strips query params, so the first two should collapse to one
    deduped = dedupe(results)
    assert len(deduped) == 2


def test_dedupe_removes_near_identical_titles_without_url():
    results = [
        NormalizedResult(title="Nike Air Max Running Shoe", url="", source="exa"),
        NormalizedResult(title="Nike Air Max Running Shoe ", url="", source="serp"),
    ]
    deduped = dedupe(results)
    assert len(deduped) == 1


class _FlakyProvider(SearchProvider):
    name = "flaky"

    async def _search_impl(self, query, limit):
        raise RuntimeError("simulated provider outage")


def test_provider_failure_never_raises():
    provider = _FlakyProvider(api_key="dummy-key", timeout_s=1)

    async def _run():
        return await provider.search("shoes", 5)

    results = asyncio.run(_run())
    assert results == []


def test_unconfigured_provider_returns_empty_without_calling_network():
    provider = _FlakyProvider(api_key=None)

    async def _run():
        return await provider.search("shoes", 5)

    assert asyncio.run(_run()) == []
