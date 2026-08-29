"""
Flask routes for the AI search web UI.
"""
from __future__ import annotations

import asyncio

from flask import Blueprint, jsonify, render_template, request

from app.config import settings
from app.orchestrator.pipeline import run_query
from app.utils.logging import log

bp = Blueprint("search", __name__)


@bp.get("/")
def index():
    missing = settings.missing_keys()
    return render_template("index.html", missing_keys=missing)


@bp.post("/search")
def search():
    """
    Accepts either:
      - form submission (Content-Type: application/x-www-form-urlencoded)
      - JSON body     (Content-Type: application/json)

    Returns JSON so the front-end can handle it without a full page reload.
    """
    if request.is_json:
        body = request.get_json(silent=True) or {}
        query = (body.get("query") or "").strip()
        no_cache = bool(body.get("no_cache", False))
        no_store = bool(body.get("no_store", False))
    else:
        query = (request.form.get("query") or "").strip()
        no_cache = request.form.get("no_cache") == "true"
        no_store = request.form.get("no_store") == "true"

    if not query:
        return jsonify({"error": "Query cannot be empty."}), 400

    try:
        log.info(f"Web search request: {query!r}")
        result = asyncio.run(
            run_query(
                query,
                use_cache=not no_cache,
                store_in_vector_db=False if no_store else None,
            )
        )
        return jsonify(result)
    except Exception as exc:
        log.error(f"Web search error: {exc!r}")
        return jsonify({"error": str(exc)}), 500


@bp.get("/health")
def health():
    return jsonify({"status": "ok", "missing_keys": settings.missing_keys()})
