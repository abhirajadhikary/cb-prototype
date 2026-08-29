"""
Vector store for query/result/summary embeddings, enabling retrieval for
future similar queries.

Uses `faiss` (IndexFlatIP over normalized vectors, i.e. cosine similarity)
when installed. Falls back to a small brute-force numpy/pure-python cosine
search otherwise -- same public interface either way, so callers never need
to know which backend is active. Persistence is enabled by default and
writes to `settings.vector_store_path`.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any

from app.config import settings
from app.utils.logging import log
from app.vectorstore.embeddings import embed
from app.vectorstore.persistence import MetadataStore


@dataclass
class VectorHit:
    id: str
    text: str
    metadata: dict[str, Any]
    score: float


class VectorStore:
    """Public interface: add(), search(), save(), load()."""

    def __init__(self, path: str | None = None, dim: int | None = None):
        self.path = path or settings.vector_store_path
        self.dim = dim or settings.embedding_dim
        self.meta_store = MetadataStore(self.path)
        self._use_faiss = self._try_import_faiss()
        self._ids: list[str] = []
        self._vectors: list[list[float]] = []  # only used in the fallback backend
        self._metadata: dict[str, dict[str, Any]] = {}
        self._index = None
        self.load()

    def _try_import_faiss(self) -> bool:
        try:
            import faiss  # noqa: F401

            return True
        except Exception:
            log.warning("faiss not installed -- vector store falling back to brute-force numpy/python backend")
            return False

    # -- public API -------------------------------------------------------

    def add(self, text: str, metadata: dict[str, Any] | None = None, doc_id: str | None = None) -> str:
        doc_id = doc_id or str(uuid.uuid4())
        vec = embed(text, dim=self.dim)
        metadata = dict(metadata or {})
        metadata["_text"] = text

        if self._use_faiss:
            import numpy as np
            import faiss

            if self._index is None:
                self._index = faiss.IndexFlatIP(self.dim)
            arr = np.array([vec], dtype="float32")
            faiss.normalize_L2(arr)
            self._index.add(arr)
        else:
            self._vectors.append(vec)

        self._ids.append(doc_id)
        self._metadata[doc_id] = metadata
        return doc_id

    def search(self, query_text: str, k: int = 5) -> list[VectorHit]:
        if not self._ids:
            return []
        query_vec = embed(query_text, dim=self.dim)

        if self._use_faiss:
            import numpy as np
            import faiss

            if self._index is None or self._index.ntotal == 0:
                return []
            arr = np.array([query_vec], dtype="float32")
            faiss.normalize_L2(arr)
            k = min(k, self._index.ntotal)
            scores, indices = self._index.search(arr, k)
            hits = []
            for score, idx in zip(scores[0], indices[0]):
                if idx < 0 or idx >= len(self._ids):
                    continue
                doc_id = self._ids[idx]
                meta = self._metadata.get(doc_id, {})
                hits.append(VectorHit(id=doc_id, text=meta.get("_text", ""), metadata=meta, score=float(score)))
            return hits

        # brute-force fallback
        scored = []
        for doc_id, vec in zip(self._ids, self._vectors):
            score = _cosine(query_vec, vec)
            scored.append((score, doc_id))
        scored.sort(key=lambda t: t[0], reverse=True)
        hits = []
        for score, doc_id in scored[:k]:
            meta = self._metadata.get(doc_id, {})
            hits.append(VectorHit(id=doc_id, text=meta.get("_text", ""), metadata=meta, score=score))
        return hits

    def save(self) -> None:
        self.meta_store.save(self._metadata)
        try:
            self.meta_store.index_path.write_text(json.dumps({"ids": self._ids}))
        except Exception as exc:
            log.warning(f"vectorstore: failed writing id list: {exc!r}")

        if self._use_faiss and self._index is not None:
            import faiss

            try:
                faiss.write_index(self._index, str(self.meta_store.index_path.with_suffix(".bin")))
            except Exception as exc:
                log.warning(f"vectorstore: failed writing faiss index: {exc!r}")
        elif not self._use_faiss:
            try:
                self.meta_store.vectors_path.write_text(json.dumps(dict(zip(self._ids, self._vectors))))
            except Exception as exc:
                log.warning(f"vectorstore: failed writing fallback vectors: {exc!r}")

    def load(self) -> None:
        self._metadata = self.meta_store.load()
        ids_path = self.meta_store.index_path
        if ids_path.exists():
            try:
                self._ids = json.loads(ids_path.read_text()).get("ids", [])
            except Exception:
                self._ids = []
        else:
            self._ids = list(self._metadata.keys())

        if self._use_faiss:
            import faiss

            bin_path = self.meta_store.index_path.with_suffix(".bin")
            if bin_path.exists():
                try:
                    self._index = faiss.read_index(str(bin_path))
                except Exception as exc:
                    log.warning(f"vectorstore: failed loading faiss index, starting fresh: {exc!r}")
                    self._index = faiss.IndexFlatIP(self.dim)
            else:
                self._index = faiss.IndexFlatIP(self.dim)
        else:
            if self.meta_store.vectors_path.exists():
                try:
                    self._vectors = list(json.loads(self.meta_store.vectors_path.read_text()).values())
                except Exception:
                    self._vectors = []


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5 or 1.0
    norm_b = sum(y * y for y in b) ** 0.5 or 1.0
    return dot / (norm_a * norm_b)
