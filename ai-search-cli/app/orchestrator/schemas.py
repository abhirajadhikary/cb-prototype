"""Pydantic schemas shared across the pipeline -- these define the stable,
machine-parseable contract described in the spec's "Output Format" section."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class QueryIntent(BaseModel):
    intent: str = "general_search"
    category: Optional[str] = None
    budget: Optional[float] = None
    currency: Optional[str] = "USD"
    wants_multiple_recommendations: bool = True
    response_style: str = "concise"
    keywords: list[str] = Field(default_factory=list)


class NormalizedResult(BaseModel):
    title: str
    snippet: str = ""
    url: str = ""
    source: str
    relevance_score: float = 0.5
    price: Optional[float] = None
    currency: Optional[str] = None
    tags: list[str] = Field(default_factory=list)
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class ReviewedResult(NormalizedResult):
    passed_review: bool = True
    review_notes: str = ""
    flags: list[str] = Field(default_factory=list)


class RankedResult(ReviewedResult):
    final_score: float = 0.0
    score_breakdown: dict[str, float] = Field(default_factory=dict)
    explanation: str = ""


class FinalAnswer(BaseModel):
    summary: str
    recommendations: list[RankedResult] = Field(default_factory=list)
    reasoning: list[str] = Field(default_factory=list)
    confidence: float = 0.0


class RunQueryResponse(BaseModel):
    query: str
    intent: str
    search_sources: list[str] = Field(default_factory=list)
    reviewed_results: list[ReviewedResult] = Field(default_factory=list)
    ranked_results: list[RankedResult] = Field(default_factory=list)
    final_answer: FinalAnswer
    stored_in_vector_db: bool = False
    latency_ms: float = 0.0
    errors: list[str] = Field(default_factory=list)
