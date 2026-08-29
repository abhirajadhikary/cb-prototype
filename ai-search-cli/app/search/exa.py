"""Exa API search provider (https://exa.ai) -- neural/semantic web search."""
from __future__ import annotations

from app.search.base import RawResult, SearchProvider

_ENDPOINT = "https://api.exa.ai/search"


class ExaProvider(SearchProvider):
    name = "exa"

    async def _search_impl(self, query: str, limit: int) -> list[RawResult]:
        import httpx

        headers = {"x-api-key": self.api_key or "", "Content-Type": "application/json"}
        payload = {
            "query": query,
            "numResults": limit,
            "type": "auto",
            "contents": {"text": {"maxCharacters": 500}},
        }

        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            resp = await client.post(_ENDPOINT, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        items = data.get("results", [])
        results: list[RawResult] = []
        for item in items[:limit]:
            text = ""
            content = item.get("text")
            if isinstance(content, str):
                text = content
            results.append(
                RawResult(
                    title=item.get("title") or "",
                    url=item.get("url") or "",
                    snippet=text[:400],
                    score_hint=item.get("score"),
                    raw_payload=item,
                )
            )
        return results
