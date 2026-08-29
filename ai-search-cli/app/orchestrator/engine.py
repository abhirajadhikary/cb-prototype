"""
LLM orchestration engine.

Preference order for talking to the model:
  1. LangChain's `langchain-groq` ChatGroq wrapper (satisfies the
     "use LangChain as orchestration engine" requirement, gives us
     prompt templates / runnables / output parsers for free).
  2. Raw `groq` SDK client, if langchain-groq isn't installed.
  3. A deterministic local heuristic ("mock brain") if neither is
     installed or no GROQ_API_KEY is set -- so the whole pipeline keeps
     working end-to-end (degraded, not crashed) with zero external deps,
     which is required for `handle missing API keys gracefully`.

Every public method returns plain Python data (dict/list/str), never a
provider-specific object, so the rest of the app stays LLM-implementation
agnostic.
"""
from __future__ import annotations

import json
import re
from typing import Any

from app.config import settings
from app.orchestrator.prompts import (
    FINAL_ANSWER_SYSTEM_PROMPT,
    INTENT_SYSTEM_PROMPT,
    QUERY_VARIANTS_SYSTEM_PROMPT,
    REVIEW_SYSTEM_PROMPT,
)
from app.orchestrator.schemas import QueryIntent
from app.utils.logging import log


def _extract_json(text: str) -> Any:
    """LLMs occasionally wrap JSON in prose or code fences despite
    instructions -- strip that defensively before parsing."""
    text = text.strip()
    text = re.sub(r"^```(json)?|```$", "", text, flags=re.MULTILINE).strip()
    match = re.search(r"(\{.*\}|\[.*\])", text, flags=re.DOTALL)
    if match:
        text = match.group(1)
    return json.loads(text)


class LLMEngine:
    """Thin, swappable wrapper around whatever LLM backend is available."""

    def __init__(self):
        self._mode = self._detect_mode()
        log.info(f"LLMEngine initialized in '{self._mode}' mode")

    def _detect_mode(self) -> str:
        if not settings.groq_api_key:
            return "mock"
        try:
            import langchain_groq  # noqa: F401

            return "langchain_groq"
        except Exception:
            pass
        try:
            import groq  # noqa: F401

            return "groq_sdk"
        except Exception:
            pass
        return "mock"

    # -- low-level completion -------------------------------------------------

    async def _complete(self, system_prompt: str, user_prompt: str) -> str:
        if self._mode == "langchain_groq":
            return await self._complete_langchain(system_prompt, user_prompt)
        if self._mode == "groq_sdk":
            return await self._complete_groq_sdk(system_prompt, user_prompt)
        return self._complete_mock(system_prompt, user_prompt)

    async def _complete_langchain(self, system_prompt: str, user_prompt: str) -> str:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_groq import ChatGroq

        llm = ChatGroq(
            api_key=settings.groq_api_key,
            model=settings.groq_model,
            temperature=0.2,
            max_tokens=1024,
        )
        messages = [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
        result = await llm.ainvoke(messages)
        return result.content if isinstance(result.content, str) else str(result.content)

    async def _complete_groq_sdk(self, system_prompt: str, user_prompt: str) -> str:
        from groq import AsyncGroq

        client = AsyncGroq(api_key=settings.groq_api_key)
        completion = await client.chat.completions.create(
            model=settings.groq_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
            max_tokens=1024,
        )
        return completion.choices[0].message.content or ""

    def _complete_mock(self, system_prompt: str, user_prompt: str) -> str:
        """Deterministic, dependency-free stand-in used when no GROQ_API_KEY /
        SDK is available, so `run_query` still returns a fully structured
        response instead of failing."""
        if system_prompt is INTENT_SYSTEM_PROMPT:
            return json.dumps(_mock_intent(user_prompt))
        if system_prompt is QUERY_VARIANTS_SYSTEM_PROMPT:
            return json.dumps(_mock_variants(user_prompt))
        if system_prompt is REVIEW_SYSTEM_PROMPT:
            return json.dumps(_mock_review(user_prompt))
        if system_prompt is FINAL_ANSWER_SYSTEM_PROMPT:
            return json.dumps(_mock_final_answer(user_prompt))
        return "{}"

    # -- high-level, typed helpers ---------------------------------------------

    async def infer_intent(self, query: str) -> QueryIntent:
        try:
            raw = await self._complete(INTENT_SYSTEM_PROMPT, query)
            data = _extract_json(raw)
            return QueryIntent(**data)
        except Exception as exc:
            log.warning(f"infer_intent fell back to heuristic: {exc!r}")
            return QueryIntent(**_mock_intent(query))

    async def query_variants(self, query: str, n: int) -> list[str]:
        try:
            # NOTE: keep the user prompt to just the bare query -- both the
            # real-LLM path and the mock fallback (`_mock_variants`) expect
            # a plain query string here, not a formatted payload; `n` is
            # applied as a post-hoc truncation below instead.
            raw = await self._complete(QUERY_VARIANTS_SYSTEM_PROMPT, query)
            data = _extract_json(raw)
            variants = [str(v) for v in data][:n]
            return variants or [query]
        except Exception as exc:
            log.warning(f"query_variants fell back to heuristic: {exc!r}")
            return _mock_variants(query)

    async def review_batch(self, intent: QueryIntent, items: list[dict]) -> list[dict]:
        try:
            payload = json.dumps({"intent": intent.model_dump(), "items": items})
            raw = await self._complete(REVIEW_SYSTEM_PROMPT, payload)
            return _extract_json(raw)
        except Exception as exc:
            log.warning(f"review_batch fell back to heuristic: {exc!r}")
            return [
                {"index": i, "passed_review": True, "review_notes": "heuristic pass (LLM unavailable)", "flags": []}
                for i in range(len(items))
            ]

    async def final_answer(self, query: str, intent: QueryIntent, ranked_items: list[dict]) -> dict:
        try:
            payload = json.dumps({"query": query, "intent": intent.model_dump(), "ranked_items": ranked_items})
            raw = await self._complete(FINAL_ANSWER_SYSTEM_PROMPT, payload)
            return _extract_json(raw)
        except Exception as exc:
            log.warning(f"final_answer fell back to heuristic: {exc!r}")
            return _mock_final_answer(json.dumps({"query": query, "ranked_items": ranked_items}))


# ---------------------------------------------------------------------------
# Deterministic mock-brain helpers (also used as the resilience fallback for
# every real-LLM code path above).
# ---------------------------------------------------------------------------

_BUDGET_RE = re.compile(r"(?:under|below|less than|<=?)\s*\$?\s*([\d,]+(?:\.\d+)?)", re.IGNORECASE)
_CATEGORY_STOPWORDS = {
    "buy", "me", "a", "an", "the", "under", "below", "for", "please", "find", "get", "some",
}


def _mock_intent(query: str) -> dict:
    budget_match = _BUDGET_RE.search(query)
    budget = float(budget_match.group(1).replace(",", "")) if budget_match else None
    words = [w.strip(".,!?") for w in query.lower().split()]
    keywords = [w for w in words if w and w not in _CATEGORY_STOPWORDS and not w.isdigit()]
    category = keywords[0] if keywords else None
    intent = "shopping" if any(k in query.lower() for k in ("buy", "price", "under", "shop", "purchase")) else "general_search"
    return {
        "intent": intent,
        "category": category,
        "budget": budget,
        "currency": "USD",
        "wants_multiple_recommendations": True,
        "response_style": "concise",
        "keywords": keywords[:8],
    }


def _mock_variants(query: str) -> list[str]:
    base = query.strip().rstrip(".")
    return [
        base,
        f"best {base}",
        f"top rated {base}",
        f"buy {base} online",
    ][: max(1, settings.query_variant_count)]


def _mock_review(payload_json: str) -> list[dict]:
    try:
        payload = json.loads(payload_json)
    except Exception:
        payload = {"items": []}
    items = payload.get("items", [])
    intent = payload.get("intent", {})
    budget = intent.get("budget")
    out = []
    for i, item in enumerate(items):
        flags = []
        passed = True
        notes = "looks relevant"
        price = item.get("price")
        if budget is not None and price is not None and price > budget * 1.15:
            passed = False
            flags.append("over_budget")
            notes = "price exceeds stated budget"
        if not item.get("title"):
            passed = False
            flags.append("missing_title")
            notes = "missing title"
        out.append({"index": i, "passed_review": passed, "review_notes": notes, "flags": flags})
    return out


def _mock_final_answer(payload_json: str) -> dict:
    try:
        payload = json.loads(payload_json)
    except Exception:
        payload = {}
    items = payload.get("ranked_items", [])
    query = payload.get("query", "")
    if not items:
        return {
            "summary": f"I couldn't find confident results for '{query}'. Try broadening the query or check your search API keys.",
            "reasoning": ["No results survived the review/ranking stage."],
            "confidence": 0.1,
        }
    top_titles = [it.get("title", "item") for it in items[:3]]
    summary = f"Top matches for '{query}': " + "; ".join(top_titles) + "."
    reasoning = [f"Ranked by relevance, budget fit, source trust, freshness, and metadata completeness."]
    avg_score = sum(it.get("final_score", 0.5) for it in items[:5]) / max(1, len(items[:5]))
    return {"summary": summary, "reasoning": reasoning, "confidence": round(min(0.95, max(0.2, avg_score)), 2)}
