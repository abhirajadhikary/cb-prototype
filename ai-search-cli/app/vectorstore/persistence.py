"""Filesystem layout helpers for the vector store: an index file plus a
sidecar JSON metadata file, both under `settings.vector_store_path`."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class MetadataStore:
    """Simple JSON-backed id -> metadata map, kept alongside the vector index."""

    def __init__(self, base_path: str):
        self.base = Path(base_path)
        self.base.mkdir(parents=True, exist_ok=True)
        self.meta_file = self.base / "metadata.json"

    def load(self) -> dict[str, dict[str, Any]]:
        if not self.meta_file.exists():
            return {}
        try:
            return json.loads(self.meta_file.read_text())
        except Exception:
            return {}

    def save(self, data: dict[str, dict[str, Any]]) -> None:
        self.meta_file.write_text(json.dumps(data))

    @property
    def index_path(self) -> Path:
        return self.base / "index.faiss"

    @property
    def vectors_path(self) -> Path:
        return self.base / "vectors.json"
