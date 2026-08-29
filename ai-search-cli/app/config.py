"""
Central configuration for the search-orchestration platform.

All secrets/config are read from environment variables (optionally loaded
from a local .env file via python-dotenv, if installed). Nothing here
raises at import time if a key is missing -- providers/engines are
expected to degrade gracefully instead (see agents/search/orchestrator
modules), per the "never crash on one provider failure" requirement.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:
    from dotenv import load_dotenv  # type: ignore

    load_dotenv()
except Exception:  # pragma: no cover - dotenv is optional
    pass


def _get_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _get_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _get_bool(name: str, default: bool) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # --- LLM provider (Groq) ---
    groq_api_key: str | None = field(default_factory=lambda: os.environ.get("GROQ_API_KEY"))
    groq_model: str = field(default_factory=lambda: os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"))

    # --- Search providers ---
    exa_api_key: str | None = field(default_factory=lambda: os.environ.get("EXA_API_KEY"))
    serp_api_key: str | None = field(default_factory=lambda: os.environ.get("SERP_API_KEY"))
    tinyfish_api_key: str | None = field(default_factory=lambda: os.environ.get("TINYFISH_API_KEY"))

    # --- Networking / reliability ---
    request_timeout_s: float = field(default_factory=lambda: _get_float("REQUEST_TIMEOUT_S", 8.0))
    max_retries: int = field(default_factory=lambda: _get_int("MAX_RETRIES", 2))

    # --- Result shaping ---
    max_results_per_provider: int = field(default_factory=lambda: _get_int("MAX_RESULTS_PER_PROVIDER", 8))
    top_n_recommendations: int = field(default_factory=lambda: _get_int("TOP_N_RECOMMENDATIONS", 5))
    query_variant_count: int = field(default_factory=lambda: _get_int("QUERY_VARIANT_COUNT", 3))

    # --- Vector store ---
    vector_store_enabled: bool = field(default_factory=lambda: _get_bool("VECTOR_STORE_ENABLED", True))
    vector_store_path: str = field(
        default_factory=lambda: os.environ.get("VECTOR_STORE_PATH", str(Path.home() / ".search_cli" / "vector_store"))
    )
    embedding_dim: int = field(default_factory=lambda: _get_int("EMBEDDING_DIM", 384))

    # --- Cache ---
    cache_enabled: bool = field(default_factory=lambda: _get_bool("CACHE_ENABLED", True))
    cache_path: str = field(
        default_factory=lambda: os.environ.get("CACHE_PATH", str(Path.home() / ".search_cli" / "cache.json"))
    )
    cache_ttl_s: int = field(default_factory=lambda: _get_int("CACHE_TTL_S", 3600))

    # --- Logging ---
    log_level: str = field(default_factory=lambda: os.environ.get("LOG_LEVEL", "INFO"))

    def missing_keys(self) -> list[str]:
        """Return which optional integration keys are absent (for warnings, not errors)."""
        missing = []
        if not self.groq_api_key:
            missing.append("GROQ_API_KEY")
        if not self.exa_api_key:
            missing.append("EXA_API_KEY")
        if not self.serp_api_key:
            missing.append("SERP_API_KEY")
        if not self.tinyfish_api_key:
            missing.append("TINYFISH_API_KEY")
        return missing


settings = Settings()
