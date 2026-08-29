"""Entrypoint: `python main.py "<query>"` or `python -m app.main`."""
from __future__ import annotations

from app.cli import app

if __name__ == "__main__":
    app()
