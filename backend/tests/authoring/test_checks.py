"""Checks of drafts run off the event loop, a few at a time."""

from __future__ import annotations

import asyncio
import threading
import time

from app.authoring import checks
from app.authoring.checks import checked


async def test_only_so_many_checks_run_at_once() -> None:
    checks.configure(2)
    running = 0
    most = 0
    lock = threading.Lock()

    def slow(value: int) -> int:
        nonlocal running, most
        with lock:
            running += 1
            most = max(most, running)
        time.sleep(0.05)
        with lock:
            running -= 1
        return value * 2

    try:
        results = await asyncio.gather(*(checked(slow, value) for value in range(6)))
    finally:
        checks.configure(2)
    assert results == [0, 2, 4, 6, 8, 10]
    assert most == 2


async def test_a_check_does_not_block_the_event_loop() -> None:
    checks.configure(1)
    ticks = 0

    async def tick() -> None:
        nonlocal ticks
        while True:
            ticks += 1
            await asyncio.sleep(0.005)

    ticking = asyncio.create_task(tick())
    try:
        # Long enough for a coarse timer (Windows ticks every ~15 ms) to get several turns.
        await checked(time.sleep, 0.3)
    finally:
        ticking.cancel()
        checks.configure(2)
    assert ticks > 5


async def test_what_a_check_raises_reaches_the_caller_and_frees_its_slot() -> None:
    checks.configure(1)

    def fail() -> None:
        raise ValueError("bad draft")

    try:
        for _ in range(3):
            try:
                await checked(fail)
            except ValueError as exc:
                assert str(exc) == "bad draft"
            else:
                raise AssertionError("the error was swallowed")
        assert await checked(lambda: "still working") == "still working"
    finally:
        checks.configure(2)
