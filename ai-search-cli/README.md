# AI Search-Orchestration CLI

A single-call, CLI-based AI search-orchestration platform. Give it one
natural-language query (e.g. `"buy me a shoe under 5000"`) and it will:

1. Infer intent (category, budget, style) with a Groq-hosted LLM, orchestrated via **LangChain**.
2. Fan out to **Tinyfish**, **Exa**, and **SerpApi** in parallel.
3. Normalize, deduplicate, and run results through a **Review Agent** and a **Ranking Agent**.
4. Generate a clean, structured, machine-parseable final answer.
5. Persist embeddings of the query/results/summary to a **FAISS-backed vector store** for future similar-query retrieval.

Everything above happens behind one call: `run_query(query) -> dict`.

## Why it doesn't crash without API keys

Every external integration (Groq, Tinyfish, Exa, SerpApi, FAISS,
sentence-transformers) is optional at runtime:

- Missing search-provider keys → that provider is skipped, logged as a
  warning, and the pipeline continues with whatever providers *are*
  configured.
- Missing `GROQ_API_KEY` (or `langchain-groq`/`groq` not installed) → the
  `LLMEngine` transparently switches to a deterministic, dependency-free
  heuristic "mock brain" for intent inference, review verdicts, and the
  final summary, so the CLI still returns a fully structured response.
- Missing `faiss`/`sentence-transformers` → the vector store falls back to
  a pure-Python/NumPy brute-force cosine-similarity index with the exact
  same `add`/`search`/`save`/`load` interface.

This means you can `pip install -r requirements.txt` a minimal subset (or
even just `pydantic` + `typer`) and still run the whole pipeline end to
end in a fully degraded-but-functional mode — useful for local dev,
CI, and demos without live keys.

## Project layout

```text
app/
  main.py                 # thin delegator to app.cli
  config.py                # env-var driven Settings
  cli.py                   # Typer CLI: one-shot + interactive + --json
  orchestrator/
    engine.py               # LangChain/Groq LLM wrapper (+ mock fallback)
    prompts.py               # compact system prompts
    schemas.py                # pydantic contract (NormalizedResult -> RunQueryResponse)
    pipeline.py                # run_query(): the one orchestrating entrypoint
  agents/
    review_agent.py          # filters/flags results, batched LLM call
    ranking_agent.py           # weighted scoring (semantic/budget/trust/freshness/completeness)
    response_agent.py           # builds the final structured answer
  search/
    base.py                  # SearchProvider ABC + RawResult
    tinyfish.py / exa.py / serp.py
    normalizer.py              # RawResult -> NormalizedResult
    dedupe.py                   # URL + fuzzy-title dedup
  vectorstore/
    faiss_store.py            # FAISS (or fallback) vector index
    embeddings.py               # sentence-transformers (or hashing fallback)
    persistence.py               # on-disk metadata/index layout
  utils/
    logging.py / retries.py / cache.py / timing.py
tests/
  test_search.py, test_pipeline.py, test_vectorstore.py
main.py                    # project-root entrypoint (python main.py "...")
requirements.txt
.env.example
```

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# then fill in whichever of GROQ_API_KEY / EXA_API_KEY / SERP_API_KEY /
# TINYFISH_API_KEY you have -- all are optional, see above.
```

## Usage

One-shot:

```bash
python main.py "buy me a shoe under 5000"
```

JSON output mode:

```bash
python main.py "buy me a shoe under 5000" --json
```

Interactive mode:

```bash
python main.py
> buy me a shoe under 5000
> exit
```

Useful flags: `--no-cache` (bypass the query cache), `--no-store` (skip
writing this run to the vector store).

## Example output (`--json`, abbreviated)

```json
{
  "query": "buy me a shoe under 5000",
  "intent": "shopping",
  "search_sources": ["tinyfish", "exa", "serp"],
  "reviewed_results": [ { "title": "...", "source": "exa", "passed_review": true, "...": "..." } ],
  "ranked_results": [ { "title": "...", "final_score": 0.81, "score_breakdown": { "semantic_match": 0.9, "budget_fit": 1.0, "...": "..." } } ],
  "final_answer": {
    "summary": "Top matches for 'buy me a shoe under 5000': ...",
    "recommendations": [ "...top RankedResult objects..." ],
    "reasoning": ["Ranked by weighted relevance, budget fit, and trust."],
    "confidence": 0.78
  },
  "stored_in_vector_db": true,
  "latency_ms": 842.11,
  "errors": []
}
```

## How ranking works

Weighted score per result:

| Factor                | Weight |
|------------------------|--------|
| Semantic relevance      | 35%    |
| Budget fit               | 25%    |
| Source reliability        | 15%    |
| Freshness                  | 15%    |
| Metadata completeness       | 10%    |

Each result's `score_breakdown` and `explanation` fields make the ranking
fully auditable.

## Extending

- **New search provider**: subclass `app.search.base.SearchProvider`,
  implement `_search_impl(query, limit) -> list[RawResult]`, register it in
  `orchestrator/pipeline.py::_build_providers()`.
- **Swap the LLM**: implement the same public methods as
  `orchestrator.engine.LLMEngine` (`infer_intent`, `query_variants`,
  `review_batch`, `final_answer`) against a different provider.
- **Swap the vector store**: implement `add`/`search`/`save`/`load` with
  the same signatures as `vectorstore.faiss_store.VectorStore`.

## Testing

```bash
pytest
```

Tests run fully offline: all network calls are mocked/monkeypatched, and
the LLM engine's mock-mode plus the vector store's fallback backend mean
no external services or API keys are required to exercise the full
pipeline, including provider-failure and empty-store edge cases.

## Reliability notes

- All provider calls run concurrently via `asyncio.gather`, each wrapped
  in retry-with-backoff (`tenacity`, with a hand-rolled fallback) and a
  per-provider timeout.
- A provider exception is caught at the provider boundary and turned into
  an empty result list plus an entry in the response's `errors` array --
  it never propagates up and never aborts the run.
- Identical queries within `CACHE_TTL_S` seconds are served from a local
  JSON cache instead of re-running the full pipeline.
