"""Off-event-loop execution helpers + cooperative cancellation.

- `CancelToken`: an asyncio.Event with a mirrored threading.Event so both the
  async loop and blocking worker threads can observe cancellation.
- `run_blocking`: run a sync callable on the bounded thread pool.
- `stream_blocking`: consume a *blocking* generator (e.g. an LLM SDK stream) from
  async code, applying backpressure and honoring the cancel token.
"""

from __future__ import annotations

import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, AsyncIterator, Callable, Iterable, Optional

_EXECUTOR = ThreadPoolExecutor(max_workers=16, thread_name_prefix="kage-worker")


def executor() -> ThreadPoolExecutor:
    return _EXECUTOR


def shutdown() -> None:
    _EXECUTOR.shutdown(wait=False, cancel_futures=True)


class CancelToken:
    """Cooperative cancellation shared across the event loop and threads."""

    def __init__(self) -> None:
        self._thread_event = threading.Event()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._async_event: Optional[asyncio.Event] = None
        try:
            self._loop = asyncio.get_event_loop()
            self._async_event = asyncio.Event()
        except RuntimeError:
            pass

    def set(self) -> None:
        self._thread_event.set()
        if self._async_event is not None and self._loop is not None:
            try:
                self._loop.call_soon_threadsafe(self._async_event.set)
            except RuntimeError:
                pass

    def is_set(self) -> bool:
        return self._thread_event.is_set()

    async def wait(self) -> None:
        if self._async_event is not None:
            await self._async_event.wait()
        else:  # pragma: no cover - fallback poll
            while not self._thread_event.is_set():
                await asyncio.sleep(0.05)

    def raise_if_cancelled(self) -> None:
        if self._thread_event.is_set():
            raise asyncio.CancelledError()


async def run_blocking(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Run a blocking function on the shared pool without blocking the loop."""
    loop = asyncio.get_running_loop()
    if kwargs:
        def _call() -> Any:
            return fn(*args, **kwargs)

        return await loop.run_in_executor(_EXECUTOR, _call)
    return await loop.run_in_executor(_EXECUTOR, fn, *args)


_SENTINEL = object()


async def stream_blocking(
    make_generator: Callable[[], Iterable[Any]],
    cancel: Optional[CancelToken] = None,
    *,
    queue_size: int = 512,
) -> AsyncIterator[Any]:
    """Bridge a blocking generator into an async iterator.

    The generator runs in a worker thread and pushes items into an asyncio.Queue.
    Backpressure is applied (the producer blocks when the queue is full). On
    cancellation the producer stops pulling and the iterator ends; the underlying
    generator should also check the cancel token to stop promptly.
    """
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=queue_size)
    stop_flag = threading.Event()

    def producer() -> None:
        try:
            for item in make_generator():
                if stop_flag.is_set() or (cancel and cancel.is_set()):
                    break
                fut = asyncio.run_coroutine_threadsafe(queue.put(item), loop)
                try:
                    fut.result()  # backpressure; raises if loop gone
                except Exception:
                    break
                if stop_flag.is_set() or (cancel and cancel.is_set()):
                    break
        except Exception as exc:  # surface generator errors
            try:
                asyncio.run_coroutine_threadsafe(
                    queue.put(("__error__", exc)), loop
                ).result()
            except Exception:
                pass
        finally:
            try:
                asyncio.run_coroutine_threadsafe(queue.put(_SENTINEL), loop)
            except Exception:
                pass

    producer_future = loop.run_in_executor(_EXECUTOR, producer)
    try:
        while True:
            item = await queue.get()
            if item is _SENTINEL:
                break
            if (
                isinstance(item, tuple)
                and len(item) == 2
                and item[0] == "__error__"
            ):
                raise item[1]
            yield item
    finally:
        # Stop only THIS producer — never trip the turn-level cancel token here,
        # or normal stream completion would cancel the whole turn.
        stop_flag.set()
        # Do not await producer_future — the generator may be blocked in native
        # code; it will exit when it next checks the flag. The pool is bounded
        # and daemonized so this is safe.
        producer_future.cancel()
