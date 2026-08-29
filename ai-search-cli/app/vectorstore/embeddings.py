"""
Embedding provider.

Uses `sentence-transformers` when installed. If it (or its heavy torch
dependency) isn't available, falls back to a deterministic, dependency-free
hashing embedding -- not semantically meaningful, but stable and
dimension-matched, so `vectorstore` add/search/persist code paths still
work end-to-end without the optional ML stack installed.
"""
from __future__ import annotations

import hashlib
import math

from app.config import settings

_model = None
_model_load_attempted = False


def _get_model():
    global _model, _model_load_attempted
    if _model_load_attempted:
        return _model
    _model_load_attempted = True
    try:
        from sentence_transformers import SentenceTransformer  # type: ignore

        _model = SentenceTransformer("all-MiniLM-L6-v2")
    except Exception:
        _model = None
    return _model


def embed(text: str, dim: int | None = None) -> list[float]:
    """`dim` only affects the dependency-free hashing fallback -- a real
    sentence-transformers model has a fixed output dimensionality
    (typically 384 for all-MiniLM-L6-v2) and ignores it. Callers that need
    a specific, consistent dimension (e.g. `VectorStore`, which sizes its
    FAISS index up front) should always pass their own `dim` explicitly
    rather than relying on the global default."""
    model = _get_model()
    if model is not None:
        vec = model.encode(text, normalize_embeddings=True)
        return [float(x) for x in vec]
    return _hash_embed(text, dim or settings.embedding_dim)


def _hash_embed(text: str, dim: int) -> list[float]:
    """Deterministic bag-of-hashed-tokens embedding, L2-normalized."""
    vec = [0.0] * dim
    tokens = text.lower().split() or [""]
    for tok in tokens:
        h = int(hashlib.sha256(tok.encode("utf-8")).hexdigest(), 16)
        idx = h % dim
        sign = 1.0 if (h // dim) % 2 == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]
