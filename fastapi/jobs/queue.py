"""The :class:`JobQueue` - task registry, persistence wiring, worker loop.

A single-worker model: one :class:`asyncio.Task` polls for queued jobs at
``poll_ms`` cadence and runs them sequentially. ``stop()`` drains the
in-flight job by waiting on an :class:`asyncio.Event`, never on wall time.
"""

from __future__ import annotations

import asyncio
import traceback
from collections.abc import Awaitable, Callable
from typing import Any

from .config import ADMIN_TOKEN_ENV, JobsConfig
from .store import JobRow, JobStore

TaskHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


class UnknownTaskError(Exception):
    """Raised when ``enqueue`` is called with an unregistered task name.

    Choosing to raise at enqueue (rather than letting the worker mark the
    job failed) makes misconfiguration visible at the call site - the
    operator gets a stack trace at the API boundary rather than a silent
    ``failed`` row after the worker tick.
    """


class JobQueue:
    """A persistent background job queue with a single async worker."""

    def __init__(
        self,
        *,
        database_url: str | None = None,
        poll_ms: int | None = None,
        admin_token: str | None = None,
    ) -> None:
        self._config = JobsConfig.from_env(
            database_url=database_url,
            poll_ms=poll_ms,
            admin_token=admin_token,
        )
        self._store = JobStore(self._config.database_url)
        self._handlers: dict[str, TaskHandler] = {}
        self._worker_task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self._idle_event = asyncio.Event()
        self._idle_event.set()
        self._started = False

    @property
    def store(self) -> JobStore:
        return self._store

    @property
    def admin_token(self) -> str:
        return self._config.admin_token

    @property
    def poll_seconds(self) -> float:
        return self._config.poll_ms / 1000.0

    @property
    def worker_running(self) -> bool:
        return self._worker_task is not None and not self._worker_task.done()

    def task(self, name: str) -> Callable[[TaskHandler], TaskHandler]:
        """Register a handler under ``name``. Used as a decorator."""

        def _decorator(handler: TaskHandler) -> TaskHandler:
            self._handlers[name] = handler
            return handler

        return _decorator

    def register(self, name: str, handler: TaskHandler) -> None:
        """Register a handler imperatively (useful in tests)."""
        self._handlers[name] = handler

    async def start(self, *, start_worker: bool = True) -> None:
        """Validate config, run migrations, optionally launch the worker.

        ``start_worker=False`` is intended for tests that drive the worker
        manually via :meth:`run_once` - it skips the background loop so
        the test owns scheduling deterministically.
        """
        if self._started:
            return
        if not self._config.admin_token:
            raise RuntimeError(
                f"{ADMIN_TOKEN_ENV} is not set. "
                "The jobs admin API is fail-closed: refusing to start without "
                "a bearer token. Set the environment variable before booting."
            )
        await self._store.connect()
        self._stop_event.clear()
        if start_worker:
            self._worker_task = asyncio.create_task(
                self._worker_loop(), name="fastapi-jobs-worker"
            )
        self._started = True

    async def stop(self) -> None:
        """Signal the worker, wait for the in-flight job to finish, close db."""
        if not self._started:
            return
        self._stop_event.set()
        await self._idle_event.wait()
        if self._worker_task is not None:
            try:
                await asyncio.wait_for(self._worker_task, timeout=5.0)
            except asyncio.TimeoutError:
                self._worker_task.cancel()
                try:
                    await self._worker_task
                except (asyncio.CancelledError, Exception):
                    pass
            self._worker_task = None
        await self._store.close()
        self._started = False

    async def enqueue(self, name: str, payload: dict[str, Any]) -> int:
        """Insert a job. Raises :class:`UnknownTaskError` for unknown names."""
        if name not in self._handlers:
            raise UnknownTaskError(
                f"Task {name!r} is not registered. "
                f"Known tasks: {sorted(self._handlers)!r}"
            )
        return await self._store.enqueue(name, payload)

    async def run_once(self) -> JobRow | None:
        """Run a single job synchronously. Intended for tests.

        Returns the job that was processed, or ``None`` if the queue was
        empty. This bypasses the polling loop entirely.
        """
        job = await self._store.claim_next()
        if job is None:
            return None
        await self._execute(job)
        return await self._store.get(job.id)

    async def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            job = await self._store.claim_next()
            if job is None:
                try:
                    await asyncio.wait_for(
                        self._stop_event.wait(), timeout=self.poll_seconds
                    )
                except asyncio.TimeoutError:
                    pass
                continue
            self._idle_event.clear()
            try:
                await self._execute(job)
            finally:
                self._idle_event.set()

    async def _execute(self, job: JobRow) -> None:
        handler = self._handlers.get(job.name)
        if handler is None:
            await self._store.mark_failed(
                job.id, f"Unknown task {job.name!r}"
            )
            return
        try:
            result = await handler(job.payload)
        except Exception as exc:
            tb = traceback.format_exception_only(type(exc), exc)
            await self._store.mark_failed(job.id, "".join(tb).strip())
            return
        if not isinstance(result, dict):
            await self._store.mark_failed(
                job.id,
                f"Task {job.name!r} returned {type(result).__name__}, expected dict",
            )
            return
        await self._store.mark_succeeded(job.id, result)
