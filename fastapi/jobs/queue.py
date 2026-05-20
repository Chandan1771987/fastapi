"""Job queue and single-process worker."""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Awaitable, Callable
from typing import Any

from .config import JobsConfig, read_admin_token, resolve_config
from .models import Job
from .store import JobStore

TaskHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]] | dict[str, Any]]


class UnknownTaskError(Exception):
    """Raised at ``enqueue`` time when the task name has no registered handler.

    Failing at enqueue rather than at run time gives the caller a synchronous
    error path; this is the documented design choice.
    """


class JobQueue:
    """Persistent background job queue with a single in-process async worker.

    Lifecycle:

    * Call :meth:`task` (decorator) to register handlers.
    * Call :meth:`start` on application startup — applies migrations, validates
      ``FASTAPI_JOBS_ADMIN_TOKEN`` is set, and launches the worker.
    * Call :meth:`enqueue` to insert work.
    * Call :meth:`stop` on shutdown — drains the in-flight job, then closes.
    """

    def __init__(
        self,
        *,
        database_url: str | None = None,
        poll_ms: int | None = None,
        autostart_worker: bool = True,
    ) -> None:
        self._config: JobsConfig = resolve_config(database_url, poll_ms)
        self._store = JobStore(self._config.sqlite_path)
        self._tasks: dict[str, TaskHandler] = {}
        self._worker_task: asyncio.Task[None] | None = None
        self._stop_event: asyncio.Event | None = None
        self._busy = asyncio.Event()
        self._idle = asyncio.Event()
        self._idle.set()
        self._started = False
        self._admin_token: str | None = None
        # When False, ``start()`` runs migrations and loads the token but does
        # not launch the background worker — tests use ``run_once()`` instead.
        self._autostart_worker = autostart_worker

    # ----- configuration -----

    @property
    def config(self) -> JobsConfig:
        return self._config

    @property
    def store(self) -> JobStore:
        return self._store

    @property
    def worker_running(self) -> bool:
        return self._worker_task is not None and not self._worker_task.done()

    @property
    def admin_token(self) -> str:
        if self._admin_token is None:
            raise RuntimeError(
                "Admin token has not been loaded; call queue.start() first."
            )
        return self._admin_token

    # ----- task registry -----

    def task(self, name: str) -> Callable[[TaskHandler], TaskHandler]:
        """Decorator that registers ``handler`` under ``name``."""

        def decorator(handler: TaskHandler) -> TaskHandler:
            if name in self._tasks:
                raise ValueError(f"task {name!r} is already registered")
            self._tasks[name] = handler
            return handler

        return decorator

    def has_task(self, name: str) -> bool:
        return name in self._tasks

    # ----- lifecycle -----

    async def start(self) -> None:
        if self._started:
            return
        # Fail-closed: refuse to start if the admin token is missing.
        self._admin_token = read_admin_token()
        await self._store.connect()
        await self._store.run_migrations()
        self._stop_event = asyncio.Event()
        if self._autostart_worker:
            self._worker_task = asyncio.create_task(self._run_worker())
        self._started = True

    async def stop(self) -> None:
        if not self._started:
            return
        assert self._stop_event is not None
        self._stop_event.set()
        # Wait for any in-flight job to complete before tearing down the worker.
        await self._idle.wait()
        if self._worker_task is not None:
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
            self._worker_task = None
        await self._store.close()
        self._started = False

    # ----- enqueue / execute -----

    async def enqueue(self, name: str, payload: dict[str, Any] | None = None) -> int:
        if name not in self._tasks:
            raise UnknownTaskError(
                f"No task registered under name {name!r}; "
                f"register it via @queue.task({name!r}) before enqueueing."
            )
        return await self._store.enqueue(name, payload or {})

    async def run_once(self) -> Job | None:
        """Claim and execute one job synchronously. Returns the executed job.

        Test hook: lets tests drive the worker deterministically without
        depending on the background poll interval.
        """
        job = await self._store.claim_next_queued()
        if job is None:
            return None
        await self._execute(job)
        result = await self._store.get(job.id)
        return result

    async def _execute(self, job: Job) -> None:
        handler = self._tasks.get(job.name)
        if handler is None:
            await self._store.mark_failed(
                job.id, f"unknown task: {job.name!r}"
            )
            return
        try:
            outcome = handler(job.payload)
            if inspect.isawaitable(outcome):
                outcome = await outcome
            if not isinstance(outcome, dict):
                outcome = {"value": outcome}
            await self._store.mark_succeeded(job.id, outcome)
        except Exception as exc:  # noqa: BLE001 — surface to job row
            await self._store.mark_failed(job.id, f"{type(exc).__name__}: {exc}")

    async def _run_worker(self) -> None:
        assert self._stop_event is not None
        poll_seconds = self._config.poll_ms / 1000.0
        while not self._stop_event.is_set():
            claimed = await self._store.claim_next_queued()
            if claimed is None:
                # Idle: wait for either the next poll tick or a stop signal.
                try:
                    await asyncio.wait_for(
                        self._stop_event.wait(), timeout=poll_seconds
                    )
                except asyncio.TimeoutError:
                    pass
                continue
            self._idle.clear()
            self._busy.set()
            try:
                await self._execute(claimed)
            finally:
                self._busy.clear()
                self._idle.set()
