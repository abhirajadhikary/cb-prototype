#!/usr/bin/env python
"""
Project root entrypoint, matching the spec's documented usage:

    python main.py "buy me a shoe under 5000"
    python main.py "buy me a shoe under 5000" --json
    python main.py                              # interactive mode

Thin delegator to `app.cli.app` (a Typer application) so the package can
also be run as `python -m app.main` or imported/tested as `app.cli`.
"""
from app.cli import app

if __name__ == "__main__":
    app()
