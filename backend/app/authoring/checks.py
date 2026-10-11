"""Running the checks of a draft without letting them take the process over.

Checking a draft loads it and runs every generator and grader in it: seconds of
CPU work for a large lesson. It runs in a worker thread, so the event loop keeps
serving learners, and only a few checks run at once, so that many authors saving
together queue up instead of starving everything else.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable

from app.core import metrics

_limit: asyncio.Semaphore | None = None
_size = 2


def configure(concurrency: int) -> None:
    """Set how many checks may run at once in this process."""
    global _limit, _size
    _size = max(1, concurrency)
    _limit = None  # created on first use, inside the running event loop


async def checked[**P, T](check: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
    """Run a check off the event loop, waiting for a free slot first."""
    global _limit
    if _limit is None:
        _limit = asyncio.Semaphore(_size)
    started = time.perf_counter()
    metrics.VALIDATIONS_WAITING.inc()
    try:
        await _limit.acquire()
    finally:
        metrics.VALIDATIONS_WAITING.dec()
    try:
        return await asyncio.to_thread(check, *args, **kwargs)
    finally:
        _limit.release()
        metrics.VALIDATION_SECONDS.observe(time.perf_counter() - started)
