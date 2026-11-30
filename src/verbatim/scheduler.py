"""Who hears next. A small pool of worker threads takes jobs by priority: finals first, then whole
clips, then interims (README: How it hears).

A job is a `prepare` callable that runs on the event loop when a worker takes it. It returns the
blocking work for the thread, or None to skip. So an interim reads the live window as it is when a
worker gets to it, not as it was when asked for: under load, interims are skipped rather than
queued, and nobody falls behind."""

import asyncio
import itertools
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

FINAL, CLIP, INTERIM = 0, 1, 2

Prepare = Callable[[], Callable[[], Any] | None]


class Skipped(Exception):
    pass


class Scheduler:
    def __init__(self, workers: int):
        self.workers = workers
        self._queue: asyncio.PriorityQueue = asyncio.PriorityQueue()
        self._order = itertools.count()
        self._pool = ThreadPoolExecutor(workers, thread_name_prefix="hear")
        self._tasks: list[asyncio.Task] = []

    def start(self) -> None:
        self._tasks = [asyncio.create_task(self._work()) for _ in range(self.workers)]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._pool.shutdown(wait=False, cancel_futures=True)

    def submit(self, priority: int, prepare: Prepare) -> asyncio.Future:
        """The future resolves to the work's result, or raises Skipped if `prepare` declined it."""
        future = asyncio.get_running_loop().create_future()
        self._queue.put_nowait((priority, next(self._order), prepare, future))
        return future

    async def run(self, priority: int, work: Callable[[], Any]) -> Any:
        return await self.submit(priority, lambda: work)

    @property
    def waiting(self) -> int:
        return self._queue.qsize()

    async def _work(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            _, _, prepare, future = await self._queue.get()
            if future.done():
                continue
            try:
                work = prepare()
                if work is None:
                    future.set_exception(Skipped())
                    future.exception()  # nobody may await a skipped job; mark it retrieved
                    continue
                result = await loop.run_in_executor(self._pool, work)
            except Exception as e:
                if not future.done():
                    future.set_exception(e)
                continue
            if not future.done():
                future.set_result(result)
