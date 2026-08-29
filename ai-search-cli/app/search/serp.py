"""SerpApi provider (https://serpapi.com) -- traditional search-engine results,
useful for shopping-style queries via the Google Shopping engine when a
budget/price is part of the intent."""
from __future__ import annotations

from app.search.base import RawResult, SearchProvider

_ENDPOINT = "https://serpapi.com/search.json"


class SerpProvider(SearchProvider):
    name = "serp"

    def __init__(self, api_key, timeout_s=None, engine: str = "google"):
        super().__init__(api_key, timeout_s)
        self.engine = engine

    async def _search_impl(self, query: str, limit: int) -> list[RawResult]:
        import httpx

        params = {
            "engine": self.engine,
            "q": query,
            "api_key": self.api_key,
            "num": limit,
        }

        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            resp = await client.get(_ENDPOINT, params=params)
            resp.raise_for_status()
            data = resp.json()

        items = data.get("shopping_results") or data.get("organic_results") or []
        results: list[RawResult] = []
        for item in items[:limit]:
            price = item.get("extracted_price") or item.get("price")
            results.append(
                RawResult(
                    title=item.get("title") or "",
                    url=item.get("link") or item.get("product_link") or "",
                    snippet=item.get("snippet") or item.get("source") or "",
                    price=_to_float(price),
                    currency="USD" if item.get("extracted_price") else None,
                    score_hint=None,
                    raw_payload=item,
                )
            )
        return results


def _to_float(val) -> float | None:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    try:
        digits = "".join(c for c in str(val) if c.isdigit() or c == ".")
        return float(digits) if digits else None
    except ValueError:
        return None
