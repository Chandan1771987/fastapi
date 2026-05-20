"""Tests for ``fastapi.jobs``.

The async-flow tests drive the worker manually via ``run_once`` (no wall
clock waits). The HTTP tests use ``TestClient``; the drain test uses
``httpx.AsyncClient`` + ``anyio`` events to verify ``stop()`` waits for an
in-flight job synchronously.
"""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import anyio
import pytest
from fastapi import FastAPI
from fastapi.jobs import (
    Job,
    JobQueue,
    UnknownTaskError,
    jobs_admin_router,
)
from fastapi.jobs.config import ADMIN_TOKEN_ENV
from fastapi.testclient import TestClient

TOKEN = "test-admin-token-xyz"
WRONG_TOKEN = "test-admin-token-zzz"  # same length, different bytes


pytestmark = [
    pytest.mark.anyio,
    pytest.mark.filterwarnings("ignore::DeprecationWarning"),
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def db_path(tmp_path: Path) -> str:
    return f"sqlite+aiosqlite:///{tmp_path / 'jobs.db'}"


@contextlib.asynccontextmanager
async def make_queue(
    db_path: str,
    *,
    token: str = TOKEN,
    start_worker: bool = False,
    poll_ms: int = 50,
) -> AsyncIterator[JobQueue]:
    queue = JobQueue(database_url=db_path, admin_token=token, poll_ms=poll_ms)

    @queue.task("ok_task")
    async def _ok_task(payload: dict[str, Any]) -> dict[str, Any]:
        return {"received": payload}

    @queue.task("fail_task")
    async def _fail_task(payload: dict[str, Any]) -> dict[str, Any]:
        raise RuntimeError("intentional failure")

    @queue.task("slow_task")
    async def _slow_task(payload: dict[str, Any]) -> dict[str, Any]:
        # Cooperative: wait on the event the test will set.
        event = payload.get("__event__")
        if isinstance(event, anyio.Event):
            await event.wait()
        return {"ok": True}

    await queue.start(start_worker=start_worker)
    try:
        yield queue
    finally:
        await queue.stop()


# ---------------------------------------------------------------------------
# Queue lifecycle
# ---------------------------------------------------------------------------


async def test_enqueue_inserts_queued_row(db_path: str) -> None:
    async with make_queue(db_path) as q:
        jid = await q.enqueue("ok_task", {"x": 1})
        row = await q.store.get(jid)
        assert row is not None
        assert row.status == "queued"
        assert row.payload == {"x": 1}


async def test_worker_runs_queued_job_to_success(db_path: str) -> None:
    async with make_queue(db_path) as q:
        jid = await q.enqueue("ok_task", {"value": 42})
        result_row = await q.run_once()
        assert result_row is not None
        assert result_row.id == jid
        assert result_row.status == "succeeded"
        assert result_row.result == {"received": {"value": 42}}
        assert result_row.started_at is not None
        assert result_row.finished_at is not None


async def test_failing_task_is_marked_failed(db_path: str) -> None:
    async with make_queue(db_path) as q:
        jid = await q.enqueue("fail_task", {})
        result_row = await q.run_once()
        assert result_row is not None
        assert result_row.id == jid
        assert result_row.status == "failed"
        assert result_row.error is not None
        assert "intentional failure" in result_row.error


async def test_stop_drains_in_flight_job(tmp_path: Path) -> None:
    """``stop()`` must wait for the running job - no wall-clock sleeping."""
    db = f"sqlite+aiosqlite:///{tmp_path / 'drain.db'}"
    queue = JobQueue(database_url=db, admin_token=TOKEN, poll_ms=10)
    finished_event = anyio.Event()
    started_event = anyio.Event()

    @queue.task("hold_then_done")
    async def _hold(payload: dict[str, Any]) -> dict[str, Any]:
        started_event.set()
        await finished_event.wait()
        return {"done": True}

    await queue.start(start_worker=True)
    jid = await queue.enqueue("hold_then_done", {})
    # Wait for the worker to pick up the job.
    with anyio.fail_after(2.0):
        await started_event.wait()
    row_running = await queue.store.get(jid)
    assert row_running is not None
    assert row_running.status == "running"

    async def _stopper() -> None:
        await queue.stop()

    async with anyio.create_task_group() as tg:
        tg.start_soon(_stopper)
        # Release the job; stop() must complete only after the handler returns.
        finished_event.set()

    # stop() closed the connection. Reconnect on a fresh queue to inspect.
    queue2 = JobQueue(database_url=db, admin_token=TOKEN, poll_ms=10)
    await queue2.start(start_worker=False)
    try:
        row_done = await queue2.store.get(jid)
        assert row_done is not None
        assert row_done.status == "succeeded"
    finally:
        await queue2.stop()


async def test_unknown_task_raises_at_enqueue(db_path: str) -> None:
    async with make_queue(db_path) as q:
        with pytest.raises(UnknownTaskError):
            await q.enqueue("never_registered", {})


# ---------------------------------------------------------------------------
# Migrations
# ---------------------------------------------------------------------------


async def test_migrations_apply_on_first_start(db_path: str) -> None:
    async with make_queue(db_path) as q:
        assert q.store.migrations_applied >= 2


async def test_migrations_not_reapplied_on_second_start(tmp_path: Path) -> None:
    db = f"sqlite+aiosqlite:///{tmp_path / 'mig.db'}"
    q1 = JobQueue(database_url=db, admin_token=TOKEN, poll_ms=50)
    await q1.start(start_worker=False)
    applied_first = q1.store.migrations_applied
    await q1.stop()

    q2 = JobQueue(database_url=db, admin_token=TOKEN, poll_ms=50)
    await q2.start(start_worker=False)
    applied_second = q2.store.migrations_applied
    await q2.stop()

    assert applied_first == applied_second
    assert applied_first >= 2


# ---------------------------------------------------------------------------
# Admin API - auth (use sync TestClient against an app that wires the router)
# ---------------------------------------------------------------------------


@contextlib.contextmanager
def make_test_client(
    tmp_db: Path, *, token: str = TOKEN
) -> Iterator[tuple[TestClient, JobQueue]]:
    """Build a FastAPI app with the admin router and a started queue.

    The queue's worker is intentionally not started - tests that need
    state changes call ``queue.run_once()`` synchronously via the loop
    embedded in TestClient.
    """
    db_url = f"sqlite+aiosqlite:///{tmp_db}"
    queue = JobQueue(database_url=db_url, admin_token=token, poll_ms=50)

    @queue.task("send_welcome_email")
    async def _ok(payload: dict[str, Any]) -> dict[str, Any]:
        return {"sent_to": payload.get("user_id")}

    @queue.task("crashy")
    async def _bad(payload: dict[str, Any]) -> dict[str, Any]:
        raise RuntimeError("oh no")

    app = FastAPI()

    @app.on_event("startup")
    async def _startup() -> None:
        await queue.start(start_worker=False)

    @app.on_event("shutdown")
    async def _shutdown() -> None:
        await queue.stop()

    app.include_router(jobs_admin_router(queue))

    with TestClient(app) as client:
        yield client, queue


def test_startup_without_token_raises(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """``queue.start()`` must reject an empty/unset admin token."""
    monkeypatch.delenv(ADMIN_TOKEN_ENV, raising=False)
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'noauth.db'}"
    queue = JobQueue(database_url=db_url, admin_token=None, poll_ms=50)

    async def _run() -> None:
        with pytest.raises(RuntimeError, match=ADMIN_TOKEN_ENV):
            await queue.start(start_worker=False)

    import asyncio as _asyncio

    _asyncio.run(_run())


def test_list_jobs_401_without_header(tmp_path: Path) -> None:
    with make_test_client(tmp_path / "auth1.db") as (client, _):
        resp = client.get("/admin/jobs")
        assert resp.status_code == 401
        assert resp.headers.get("WWW-Authenticate") == "Bearer"


def test_list_jobs_401_with_wrong_token(tmp_path: Path) -> None:
    with make_test_client(tmp_path / "auth2.db") as (client, _):
        resp = client.get(
            "/admin/jobs", headers={"Authorization": f"Bearer {WRONG_TOKEN}"}
        )
        assert resp.status_code == 401


def test_list_jobs_200_with_right_token(tmp_path: Path) -> None:
    with make_test_client(tmp_path / "auth3.db") as (client, _):
        resp = client.get(
            "/admin/jobs", headers={"Authorization": f"Bearer {TOKEN}"}
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body == {"items": [], "total": 0, "limit": 25, "offset": 0}


def test_constant_time_compare_used_in_module() -> None:
    """Inspection-level guarantee that auth uses hmac.compare_digest."""
    src = (Path(__file__).parent.parent / "fastapi" / "jobs" / "auth.py").read_text()
    assert "hmac.compare_digest" in src


# ---------------------------------------------------------------------------
# Admin API - JSON
# ---------------------------------------------------------------------------


async def _populate(queue: JobQueue, count_ok: int, count_fail: int) -> list[int]:
    ids: list[int] = []
    for _ in range(count_ok):
        ids.append(await queue.enqueue("send_welcome_email", {"user_id": 1}))
    for _ in range(count_fail):
        ids.append(await queue.enqueue("crashy", {}))
    # Drain everything
    while await queue.run_once() is not None:
        pass
    return ids


def test_list_pagination(tmp_path: Path) -> None:
    with make_test_client(tmp_path / "p.db") as (client, queue):
        import asyncio
        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(_populate(queue, 7, 0))
        finally:
            loop.close()
        headers = {"Authorization": f"Bearer {TOKEN}"}
        resp = client.get("/admin/jobs?limit=3&offset=0", headers=headers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 7
        assert body["limit"] == 3
        assert body["offset"] == 0
        assert len(body["items"]) == 3

        resp2 = client.get("/admin/jobs?limit=3&offset=6", headers=headers)
        assert resp2.status_code == 200
        assert len(resp2.json()["items"]) == 1


def test_list_filter_by_status(tmp_path: Path) -> None:
    with make_test_client(tmp_path / "fs.db") as (client, queue):
        import asyncio
        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(_populate(queue, 2, 3))
        finally:
            loop.close()
        headers = {"Authorization": f"Bearer {TOKEN}"}
        resp = client.get("/admin/jobs?status=failed", headers=headers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 3
        assert all(it["status"] == "failed" for it in body["items"])


def test_list_filter_by_name(tmp_path: Path) -> None:
    with make_test_client(tmp_path / "fn.db") as (client, queue):
        import asyncio
        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(_populate(queue, 2, 1))
        finally:
            loop.close()
        headers = {"Authorization": f"Bearer {TOKEN}"}
        resp = client.get(
            "/admin/jobs?name=send_welcome_email", headers=headers
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 2
        assert all(it["name"] == "send_welcome_email" for it in body["items"])


def test_get_job_404_missing(tmp_path: Path) -> None:
    with make_test_client(tmp_path / "g4.db") as (client, _):
        headers = {"Authorization": f"Bearer {TOKEN}"}
        resp = client.get("/admin/jobs/999999", headers=headers)
        assert resp.status_code == 404


def test_get_job_200_existing(tmp_path: Path) -> None:
    with make_test_client(tmp_path / "g2.db") as (client, queue):
        import asyncio
        loop = asyncio.new_event_loop()
        try:
            ids = loop.run_until_complete(_populate(queue, 1, 0))
        finally:
            loop.close()
        headers = {"Authorization": f"Bearer {TOKEN}"}
        resp = client.get(f"/admin/jobs/{ids[0]}", headers=headers)
        assert resp.status_code == 200
        assert resp.json()["id"] == ids[0]


def test_retry_succeeds_on_failed(tmp_path: Path) -> None:
    with make_test_client(tmp_path / "r1.db") as (client, queue):
        import asyncio
        loop = asyncio.new_event_loop()
        try:
            ids = loop.run_until_complete(_populate(queue, 0, 1))
        finally:
            loop.close()
        headers = {"Authorization": f"Bearer {TOKEN}"}
        resp = client.post(f"/admin/jobs/{ids[0]}/retry", headers=headers)
        assert resp.status_code == 200
        new_id = resp.json()["queued"]
        # The new job is in queued state
        det = client.get(f"/admin/jobs/{new_id}", headers=headers)
        assert det.json()["status"] == "queued"


def test_retry_409_on_non_failed(tmp_path: Path) -> None:
    with make_test_client(tmp_path / "r2.db") as (client, queue):
        import asyncio
        loop = asyncio.new_event_loop()
        try:
            ids = loop.run_until_complete(_populate(queue, 1, 0))
        finally:
            loop.close()
        headers = {"Authorization": f"Bearer {TOKEN}"}
        resp = client.post(f"/admin/jobs/{ids[0]}/retry", headers=headers)
        assert resp.status_code == 409


def test_cancel_succeeds_on_queued(tmp_path: Path) -> None:
    with make_test_client(tmp_path / "c1.db") as (client, queue):
        import asyncio
        loop = asyncio.new_event_loop()
        try:
            jid = loop.run_until_complete(
                queue.enqueue("send_welcome_email", {"user_id": 1})
            )
        finally:
            loop.close()
        headers = {"Authorization": f"Bearer {TOKEN}"}
        resp = client.post(f"/admin/jobs/{jid}/cancel", headers=headers)
        assert resp.status_code == 200
        assert resp.json()["status"] == "cancelled"
        det = client.get(f"/admin/jobs/{jid}", headers=headers)
        assert det.json()["status"] == "cancelled"


def test_cancel_409_on_terminal(tmp_path: Path) -> None:
    with make_test_client(tmp_path / "c2.db") as (client, queue):
        import asyncio
        loop = asyncio.new_event_loop()
        try:
            ids = loop.run_until_complete(_populate(queue, 1, 0))
        finally:
            loop.close()
        headers = {"Authorization": f"Bearer {TOKEN}"}
        resp = client.post(f"/admin/jobs/{ids[0]}/cancel", headers=headers)
        assert resp.status_code == 409


def test_health_endpoint(tmp_path: Path) -> None:
    with make_test_client(tmp_path / "h.db") as (client, queue):
        import asyncio
        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(
                queue.enqueue("send_welcome_email", {"user_id": 1})
            )
        finally:
            loop.close()
        headers = {"Authorization": f"Bearer {TOKEN}"}
        resp = client.get("/admin/jobs/health", headers=headers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["worker_running"] is False  # we never started the worker
        assert body["queued_count"] == 1
        assert body["migrations_applied"] >= 2


# ---------------------------------------------------------------------------
# Admin UI - static serving (skipped when build artifacts are absent)
# ---------------------------------------------------------------------------


_BUILD_INDEX = (
    Path(__file__).parent.parent
    / "fastapi"
    / "jobs"
    / "static"
    / "admin"
    / "index.html"
)


@pytest.mark.skipif(
    not _BUILD_INDEX.exists(),
    reason="React build not yet generated - run `npm run build`",
)
def test_ui_index_served(tmp_path: Path) -> None:
    with make_test_client(tmp_path / "ui1.db") as (client, _):
        resp = client.get("/admin/jobs/ui/")
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/html")
        body = resp.text
        assert 'id="root"' in body
        assert "/admin/jobs/ui/assets/" in body


@pytest.mark.skipif(
    not _BUILD_INDEX.exists(),
    reason="React build not yet generated - run `npm run build`",
)
def test_ui_asset_served(tmp_path: Path) -> None:
    assets_dir = _BUILD_INDEX.parent / "assets"
    js_files = list(assets_dir.glob("*.js"))
    assert js_files, "expected a hashed JS bundle in static/admin/assets/"
    asset_name = js_files[0].name
    with make_test_client(tmp_path / "ui2.db") as (client, _):
        resp = client.get(f"/admin/jobs/ui/assets/{asset_name}")
        assert resp.status_code == 200
        ctype = resp.headers["content-type"]
        assert "javascript" in ctype or "ecmascript" in ctype


# ---------------------------------------------------------------------------
# Pydantic model smoke
# ---------------------------------------------------------------------------


def test_job_model_round_trip() -> None:
    j = Job(
        id=1,
        name="x",
        payload={"a": 1},
        status="queued",
        created_at="2026-05-21T00:00:00+00:00",
    )
    dumped = j.model_dump()
    re_loaded = Job.model_validate(dumped)
    assert re_loaded == j
