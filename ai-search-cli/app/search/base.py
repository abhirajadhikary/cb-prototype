"""
Abstract base class every search provider implements, plus the raw result
container returned before normalization.

Design goal (per spec): search APIs are abstracted behind a common
interface so agents/orchestrator never need to know provider-specific
details, and new providers can be added by subclassing `SearchProvider`.
"""
from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Any

from app.config import settings
from app.utils.logging import log
from app.utils.retries import async_retry


@dataclass
class RawResult:
    """Provider-native result, prior to schema normalization."""

    title: str
    url: str
    snippet: str = ""
    price: float | None = None
    currency: str | None = None
    tags: list[str] = field(default_factory=list)
    score_hint: float | None = None  # provider's own relevance/rank signal, if any
    raw_payload: dict[str, Any] = field(default_factory=dict)


class SearchProvider(abc.ABC):
    """Base class for a pluggable search backend (Tinyfish, Exa, Serp, ...)."""

    name: str = "base"

    def __init__(self, api_key: str | None, timeout_s: float | None = None):
        self.api_key = api_key
        self.timeout_s = timeout_s or settings.request_timeout_s

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    async def search(self, query: str, limit: int) -> list[RawResult]:
        """Public entrypoint: never raises. Returns [] and logs on any failure
        so one provider going down never takes the whole pipeline with it."""
        if not self.is_configured:
            log.warning(f"[{self.name}] skipped: no API key configured")
            return []
        try:
            return await self._search_with_retry(query, limit)
        except Exception as exc:  # noqa: BLE001 - intentional isolation boundary
            log.error(f"[{self.name}] search failed: {exc!r}")
            return []

    async def _search_with_retry(self, query: str, limit: int) -> list[RawResult]:
        decorated = async_retry(max_attempts=settings.max_retries + 1)(self._search_impl)
        return await decorated(query, limit)

    @abc.abstractmethod
    async def _search_impl(self, query: str, limit: int) -> list[RawResult]:
        """Provider-specific implementation. May raise -- caller handles it."""
        raise NotImplementedError
