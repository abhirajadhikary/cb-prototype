"""
Typer-based CLI. Supports one-shot mode:

    python main.py "buy me a shoe under 5000"
    python main.py "buy me a shoe under 5000" --json

and interactive chat-loop mode:

    python main.py
"""
from __future__ import annotations

import asyncio
import json as json_lib

import typer

from app.config import settings
from app.orchestrator.pipeline import run_query
from app.utils.logging import log

app = typer.Typer(add_completion=False, help="AI search-orchestration CLI")


def _print_human(result: dict) -> None:
    final = result.get("final_answer", {})
    typer.secho(f"\nQuery: {result.get('query')}", bold=True)
    typer.echo(f"Intent: {result.get('intent')}   |   Sources: {', '.join(result.get('search_sources', []))}")
    typer.echo(f"Latency: {result.get('latency_ms')} ms   |   Stored in vector DB: {result.get('stored_in_vector_db')}")

    typer.secho("\nSummary:", bold=True)
    typer.echo(final.get("summary", "(no summary)"))

    recs = final.get("recommendations", [])
    if recs:
        typer.secho("\nTop recommendations:", bold=True)
        for i, r in enumerate(recs, 1):
            price = f" — {r.get('price')} {r.get('currency') or ''}".rstrip() if r.get("price") is not None else ""
            typer.echo(f"  {i}. {r.get('title')}{price}  [{r.get('source')}]  score={r.get('final_score')}")
            if r.get("url"):
                typer.echo(f"     {r.get('url')}")

    reasoning = final.get("reasoning", [])
    if reasoning:
        typer.secho("\nReasoning:", bold=True)
        for line in reasoning:
            typer.echo(f"  - {line}")

    typer.echo(f"\nConfidence: {final.get('confidence')}")

    errors = result.get("errors", [])
    if errors:
        typer.secho("\nWarnings/errors:", bold=True, fg=typer.colors.YELLOW)
        for e in errors:
            typer.echo(f"  ! {e}")


def _warn_missing_keys() -> None:
    missing = settings.missing_keys()
    if missing:
        log.warning(f"Running with missing keys (degraded mode): {', '.join(missing)}")


@app.command()
def main(
    query: str = typer.Argument(None, help="Natural-language search query. Omit to enter interactive mode."),
    json_output: bool = typer.Option(False, "--json", help="Print the full structured JSON response."),
    no_cache: bool = typer.Option(False, "--no-cache", help="Bypass the query cache."),
    no_store: bool = typer.Option(False, "--no-store", help="Do not persist to the vector store for this run."),
):
    """Run one query, or start an interactive loop if no query is given."""
    _warn_missing_keys()

    if query:
        result = asyncio.run(run_query(query, use_cache=not no_cache, store_in_vector_db=None if not no_store else False))
        _emit(result, json_output)
        raise typer.Exit(code=0)

    typer.secho("Interactive mode. Type a query, or 'exit'/'quit' to leave.", bold=True)
    while True:
        try:
            user_input = typer.prompt(">")
        except (EOFError, KeyboardInterrupt):
            typer.echo("\nBye.")
            break
        if user_input.strip().lower() in {"exit", "quit"}:
            typer.echo("Bye.")
            break
        if not user_input.strip():
            continue
        result = asyncio.run(run_query(user_input, use_cache=not no_cache, store_in_vector_db=None if not no_store else False))
        _emit(result, json_output)


def _emit(result: dict, json_output: bool) -> None:
    if json_output:
        typer.echo(json_lib.dumps(result, indent=2, default=str))
    else:
        _print_human(result)


if __name__ == "__main__":
    app()
