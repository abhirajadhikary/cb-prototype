"""
Tinyfish search provider.

Tinyfish's public API surface varies by plan/product; this integration is
written against a generic "agentic web search/action" REST shape
(POST {query, limit} -> {results: [...]})  so it is easy to adapt to the
exact endpoint your Tinyfish account exposes -- adjust `_ENDPOINT` and the
field mapping in `_search_impl` as needed.
"""
from __future__ import annotations

from app.search.base import RawResult, SearchProvider

# Correct endpoint per https://tinyfish.mintlify.app/search-api/reference
_ENDPOINT = "https://api.search.tinyfish.ai/"


class TinyfishProvider(SearchProvider):
    name = "tinyfish"

    async def _search_impl(self, query: str, limit: int) -> list[RawResult]:
        import httpx

        # Search API is GET with query params; auth via X-API-Key header
        headers = {"X-API-Key": self.api_key}
        params  = {"query": query}

        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            resp = await client.get(_ENDPOINT, params=params, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        # Response shape: {query, results: [{position, domain, title, snippet, url, date?}], total, page}
        items = data.get("results", data.get("items", []))
        results: list[RawResult] = []
        for item in items[:limit]:
            results.append(
                RawResult(
                    title=item.get("title") or item.get("name") or "",
                    url=item.get("url") or item.get("link") or "",
                    snippet=item.get("snippet") or item.get("description") or "",
                    price=_to_float(item.get("price")),
                    currency=item.get("currency"),
                    tags=item.get("tags") or [],
                    score_hint=item.get("score"),
                    raw_payload=item,
                )
            )
        return results


def _to_float(val) -> float | None:
    try:
        return float(val) if val is not None else None
    except (TypeError, ValueError):
        return None
