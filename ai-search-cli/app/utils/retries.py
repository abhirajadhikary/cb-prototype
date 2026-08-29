"""
Retry helpers. Prefers `tenacity` when installed; falls back to a small
hand-rolled exponential-backoff decorator so the project still runs in
environments without the optional dependency installed.
"""
from __future__ import annotations

import asyncio
import functools
import random
from typing import Any, Callable, TypeVar

T = TypeVar("T")

try:
    from tenacity import (  # type: ignore
        retry,
        stop_after_attempt,
        wait_exponential,
        retry_if_exception_type,
    )

    def async_retry(max_attempts: int = 3, base_delay: float = 0.5):
        return retry(
            stop=stop_after_attempt(max_attempts),
            wait=wait_exponential(multiplier=base_delay, min=base_delay, max=8),
            retry=retry_if_exception_type(Exception),
            reraise=True,
        )

except Exception:  # pragma: no cover - fallback path

    def async_retry(max_attempts: int = 3, base_delay: float = 0.5):
        def decorator(func: Callable[..., Any]):
            @functools.wraps(func)
            async def wrapper(*args, **kwargs):
                attempt = 0
                while True:
                    attempt += 1
                    try:
                        return await func(*args, **kwargs)
                    except Exception:
                        if attempt >= max_attempts:
                            raise
                        delay = base_delay * (2 ** (attempt - 1)) + random.uniform(0, 0.1)
                        await asyncio.sleep(delay)

            return wrapper

        return decorator
