"""Normalize provider-native `RawResult`s into the common
`NormalizedResult` schema shared by the rest of the pipeline."""
from __future__ import annotations

from app.orchestrator.schemas import NormalizedResult
from app.search.base import RawResult


def normalize(raw: RawResult, source: str) -> NormalizedResult:
    return NormalizedResult(
        title=raw.title.strip() or "(untitled)",
        snippet=raw.snippet.strip(),
        url=raw.url,
        source=source,
        relevance_score=_clamp01(raw.score_hint),
        price=raw.price,
        currency=raw.currency,
        tags=raw.tags,
        raw_payload=raw.raw_payload,
    )


def normalize_all(raw_by_source: dict[str, list[RawResult]]) -> list[NormalizedResult]:
    out: list[NormalizedResult] = []
    for source, raws in raw_by_source.items():
        for raw in raws:
            if not raw.url and not raw.title:
                continue
            out.append(normalize(raw, source))
    return out


def _clamp01(val: float | None) -> float:
    if val is None:
        return 0.5  # neutral default when a provider gives no relevance signal
    return max(0.0, min(1.0, float(val)))
