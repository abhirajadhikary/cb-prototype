"""Small timing helpers used to populate `latency_ms` in the final response."""
from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import dataclass


@dataclass
class Elapsed:
    ms: float = 0.0


@contextmanager
def timer():
    """Usage:
        with timer() as t:
            ... work ...
        print(t.ms)
    """
    e = Elapsed()
    start = time.perf_counter()
    try:
        yield e
    finally:
        e.ms = (time.perf_counter() - start) * 1000.0
