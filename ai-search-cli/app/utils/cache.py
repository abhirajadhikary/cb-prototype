"""
Very small on-disk TTL cache keyed by a hash of the query string, used to
avoid re-running the whole pipeline (and re-spending LLM/search calls) for
a repeated identical query within `cache_ttl_s` seconds.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Optional


class QueryCache:
    def __init__(self, path: str, ttl_s: int = 3600, enabled: bool = True):
        self.path = Path(path)
        self.ttl_s = ttl_s
        self.enabled = enabled
        if self.enabled:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _key(query: str) -> str:
        return hashlib.sha256(query.strip().lower().encode("utf-8")).hexdigest()

    def _load(self) -> dict:
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text())
        except Exception:
            return {}

    def _save(self, data: dict) -> None:
        try:
            self.path.write_text(json.dumps(data))
        except Exception:
            pass

    def get(self, query: str) -> Optional[dict]:
        if not self.enabled:
            return None
        data = self._load()
        entry = data.get(self._key(query))
        if not entry:
            return None
        if time.time() - entry.get("_cached_at", 0) > self.ttl_s:
            return None
        return entry.get("value")

    def set(self, query: str, value: dict) -> None:
        if not self.enabled:
            return
        data = self._load()
        data[self._key(query)] = {"_cached_at": time.time(), "value": value}
        self._save(data)
