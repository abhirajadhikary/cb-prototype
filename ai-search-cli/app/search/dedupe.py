"""Deduplicate normalized results across providers.

Two results are treated as duplicates when they share a normalized URL, or
(failing that) when their titles are near-identical -- catches the common
case where the same product page is indexed slightly differently by two
search providers.
"""
from __future__ import annotations

import difflib
from urllib.parse import urlsplit, urlunsplit

from app.orchestrator.schemas import NormalizedResult


def _normalize_url(url: str) -> str:
    if not url:
        return ""
    parts = urlsplit(url.strip().lower())
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def dedupe(results: list[NormalizedResult], title_similarity_threshold: float = 0.92) -> list[NormalizedResult]:
    seen_urls: set[str] = set()
    kept: list[NormalizedResult] = []

    for r in results:
        norm_url = _normalize_url(r.url)
        if norm_url and norm_url in seen_urls:
            continue

        is_dup = False
        if not norm_url:
            for existing in kept:
                ratio = difflib.SequenceMatcher(None, r.title.lower(), existing.title.lower()).ratio()
                if ratio >= title_similarity_threshold:
                    is_dup = True
                    break
        if is_dup:
            continue

        if norm_url:
            seen_urls.add(norm_url)
        kept.append(r)

    return kept
