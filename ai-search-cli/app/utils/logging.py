"""Logging setup. Uses structlog if available, otherwise stdlib logging."""
from __future__ import annotations

import logging
import sys


def setup_logging(level: str = "INFO"):
    """Configure and return a logger-like object with .info/.warning/.error/.debug."""
    try:
        import structlog  # type: ignore

        logging.basicConfig(
            format="%(message)s", stream=sys.stderr, level=getattr(logging, level.upper(), logging.INFO)
        )
        structlog.configure(
            wrapper_class=structlog.make_filtering_bound_logger(getattr(logging, level.upper(), logging.INFO)),
            processors=[
                structlog.processors.TimeStamper(fmt="iso"),
                structlog.processors.add_log_level,
                structlog.dev.ConsoleRenderer(),
            ],
        )
        return structlog.get_logger("search_cli")
    except Exception:
        logger = logging.getLogger("search_cli")
        if not logger.handlers:
            handler = logging.StreamHandler(sys.stderr)
            handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
            logger.addHandler(handler)
        logger.setLevel(getattr(logging, level.upper(), logging.INFO))
        return logger


log = setup_logging()
