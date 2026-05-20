"""Tests for the ``fastapi.jobs`` module.

Covers the queue lifecycle, the SQL migration runner, the bearer-token auth
dependency, the admin JSON API, and the static UI mount. The async-flow tests
drive the worker deterministically via :meth:`JobQueue.run_once` instead of
real time, so the suite is stable under load and CPU starvation.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.jobs import Job, JobQueue, UnknownTaskError, jobs_admin_router
from fastapi.jobs.config import ADMIN_TOKEN_ENV
from fastapi.jobs.migrations import APPLIED_TABLE, discover_migrations
from fastapi.testclient import TestClient

TEST_TOKEN = "test-token-please-rotate"


# --------------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------------


@pytest.fixture
def db_url(tmp_path: Path) -> str:
    return f"sqlite+aiosqlite:///{tmp_path / 'jobs.db'}"


@pytest.fixture
def admin_token(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv(ADMIN_TOKEN_ENV, TEST_TOKEN)
    return TEST_TOKEN


@pytest.fixture
def auth_header(admin_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {admin_token}"}


def _build_queue(db_url: str, *, autostart_worker: bool = False) -> JobQueue:
    return JobQueue(database_url=db_url, autostart_worker=autostart_worker)


@asynccontextmanager
async def _started(queue: JobQueue) -> AsyncIterator[JobQueue]:
    await queue.start()
    try:
        yield queue
    finally:
        await queue.stop()


def _run(coro):  # type: ignore[no-untyped-def]
    return asyncio.run(coro)


@pytest.fixture
def client_factory(db_url: str, admin_token: str) -> Iterator:
    """Build a TestClient wired to a JobQueue with the worker disabled.

    Yields a callable returning ``(client, queue)`` so individual tests can
    register tasks before the lifespan starts the queue.
    """
    queues: list[JobQueue] = []

    def make(*, autostart_worker: bool = False) -> tuple[TestClient, JobQueue]:
        queue = JobQueue(database_url=db_url, autostart_worker=autostart_worker)
        queues.append(queue)

        @asynccontextmanager
        async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
            await queue.start()
            try:
                yield
            finally:
                await queue.stop()

        app = FastAPI(lifespan=lifespan)
        app.include_router(jobs_admin_router(queue))
        client = TestClient(app)
        return client, queue

    yield make


# --------------------------------------------------------------------------
# Queue lifecycle (1-5)
# --------------------------------------------------------------------------


def test_enqueue_inserts_queued_row(db_url: str, admin_token: str) -> None:
    async def main() -> None:
        queue = _build_queue(db_url)

        @queue.task("echo")
        async def echo(payload: dict[str, object]) -> dict[str, object]:
            return payload

        async with _started(queue):
            job_id = await queue.enqueue("echo", {"hello": "world"})
            job = await queue.store.get(job_id)
            assert job is not None
            assert job.id == job_id
            assert job.status == "queued"
            assert job.payload == {"hello": "world"}
            assert job.started_at is None

    _run(main())


def test_worker_runs_job_to_succeeded(db_url: str, admin_token: str) -> None:
    async def main() -> None:
        queue = _build_queue(db_url)

        @queue.task("add")
        async def add(payload: dict[str, int]) -> dict[str, int]:
            return {"sum": payload["a"] + payload["b"]}

        async with _started(queue):
            jid = await queue.enqueue("add", {"a": 2, "b": 3})
            done = await queue.run_once()
            assert done is not None
            assert done.id == jid
            assert done.status == "succeeded"
            assert done.result == {"sum": 5}
            assert done.started_at is not None
            assert done.finished_at is not None

    _run(main())


def test_failing_task_marks_failed_with_error(db_url: str, admin_token: str) -> None:
    async def main() -> None:
        queue = _build_queue(db_url)

        @queue.task("boom")
        def boom(_: dict[str, object]) -> dict[str, object]:
            raise RuntimeError("kaboom")

        async with _started(queue):
            await queue.enqueue("boom", {})
            done = await queue.run_once()
            assert done is not None
            assert done.status == "failed"
            assert done.error is not None
            assert "kaboom" in done.error
            assert "RuntimeError" in done.error

    _run(main())


def test_stop_drains_in_flight_job(db_url: str, admin_token: str) -> None:
    """``stop()`` must wait for the currently executing handler to return."""

    async def main() -> None:
        queue = _build_queue(db_url, autostart_worker=True)
        gate = asyncio.Event()
        ran = asyncio.Event()

        @queue.task("slow")
        async def slow(_: dict[str, object]) -> dict[str, object]:
            ran.set()
            await gate.wait()
            return {"done": True}

        async with _started(queue):
            await queue.enqueue("slow", {})
            await ran.wait()  # worker has picked up the job
            stop_task = asyncio.create_task(queue.stop())
            # stop() must not have completed yet — handler is still blocked.
            await asyncio.sleep(0)
            assert not stop_task.done()
            gate.set()
            await stop_task

        # The job completed and was marked succeeded before stop() returned.
        queue2 = _build_queue(db_url)
        async with _started(queue2):
            jobs, _total = await queue2.store.list()
            assert len(jobs) == 1
            assert jobs[0].status == "succeeded"

    _run(main())


def test_enqueue_unknown_task_raises(db_url: str, admin_token: str) -> None:
    """The documented choice is to fail fast at enqueue time."""

    async def main() -> None:
        queue = _build_queue(db_url)
        async with _started(queue):
            with pytest.raises(UnknownTaskError):
                await queue.enqueue("nope", {})

    _run(main())


# --------------------------------------------------------------------------
# Migrations (6-7)
# --------------------------------------------------------------------------


def test_migrations_apply_in_lexical_order(db_url: str, admin_token: str) -> None:
    versions = [v for v, _name, _sql in discover_migrations()]
    assert versions == sorted(versions)
    assert len(versions) >= 2  # spec requires at least two

    async def main() -> None:
        queue = _build_queue(db_url)
        async with _started(queue):
            assert queue.store.migrations_applied == len(versions)
            # Verify the expected schema is in place.
            conn = queue.store._require_conn()  # type: ignore[attr-defined]
            cur = await conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' "
                "AND name='ix_jobs_status_created_at'"
            )
            row = await cur.fetchone()
            await cur.close()
            assert row is not None  # 0002 was applied

    _run(main())


def test_migrations_not_reapplied_on_second_start(
    db_url: str, admin_token: str
) -> None:
    async def main() -> None:
        queue1 = _build_queue(db_url)
        async with _started(queue1):
            first = queue1.store.migrations_applied
        queue2 = _build_queue(db_url)
        async with _started(queue2):
            assert queue2.store.migrations_applied == first
            conn = queue2.store._require_conn()  # type: ignore[attr-defined]
            cur = await conn.execute(f"SELECT COUNT(*) FROM {APPLIED_TABLE}")
            row = await cur.fetchone()
            await cur.close()
            assert row is not None
            assert int(row[0]) == first

    _run(main())


# --------------------------------------------------------------------------
# Admin API — auth (8-12)
# --------------------------------------------------------------------------


def test_start_without_admin_token_raises(
    db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(ADMIN_TOKEN_ENV, raising=False)

    async def main() -> None:
        queue = _build_queue(db_url)
        with pytest.raises(RuntimeError, match=ADMIN_TOKEN_ENV):
            await queue.start()

    _run(main())


def test_admin_list_requires_auth(client_factory) -> None:  # type: ignore[no-untyped-def]
    client, _queue = client_factory()
    with client:
        response = client.get("/admin/jobs")
    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == "Bearer"


def test_admin_list_rejects_wrong_token(client_factory) -> None:  # type: ignore[no-untyped-def]
    client, _queue = client_factory()
    with client:
        response = client.get(
            "/admin/jobs", headers={"Authorization": "Bearer not-the-token"}
        )
    assert response.status_code == 401


def test_admin_list_accepts_right_token(
    client_factory,  # type: ignore[no-untyped-def]
    auth_header: dict[str, str],
) -> None:
    client, _queue = client_factory()
    with client:
        response = client.get("/admin/jobs", headers=auth_header)
    assert response.status_code == 200
    body = response.json()
    assert body == {"items": [], "total": 0, "limit": 25, "offset": 0}


def test_admin_list_rejects_wrong_prefix_token(
    client_factory,  # type: ignore[no-untyped-def]
) -> None:
    client, _queue = client_factory()
    with client:
        # Same length as the real token but different first byte; would pass
        # a length-prefix shortcut comparator and fail compare_digest.
        wrong = "X" + TEST_TOKEN[1:]
        response = client.get(
            "/admin/jobs", headers={"Authorization": f"Bearer {wrong}"}
        )
    assert response.status_code == 401


# --------------------------------------------------------------------------
# Admin API — JSON (13-19)
# --------------------------------------------------------------------------


def _seed_jobs(queue: JobQueue) -> None:
    @queue.task("send_welcome_email")
    async def send_welcome(p: dict[str, object]) -> dict[str, object]:
        return {"to": p.get("user_id")}

    @queue.task("explode")
    def explode(_: dict[str, object]) -> dict[str, object]:
        raise ValueError("nope")


async def _seed_and_run(queue: JobQueue) -> dict[str, int]:
    """Enqueue a few jobs and drive them to terminal states. Returns ids."""
    j_ok = await queue.enqueue("send_welcome_email", {"user_id": 1})
    j_fail = await queue.enqueue("explode", {})
    j_queued = await queue.enqueue("send_welcome_email", {"user_id": 2})
    await queue.run_once()  # ok
    await queue.run_once()  # fail
    return {"ok": j_ok, "fail": j_fail, "queued": j_queued}


def test_admin_list_pagination(
    client_factory,  # type: ignore[no-untyped-def]
    auth_header: dict[str, str],
) -> None:
    client, queue = client_factory()
    _seed_jobs(queue)
    with client:
        # Trigger lifespan
        async def setup() -> None:
            for i in range(5):
                await queue.enqueue("send_welcome_email", {"user_id": i})

        # The lifespan opened on first request; do setup via the queue.
        client.get("/admin/jobs", headers=auth_header)
        _run(setup())
        page1 = client.get("/admin/jobs?limit=2&offset=0", headers=auth_header).json()
        page2 = client.get("/admin/jobs?limit=2&offset=2", headers=auth_header).json()
    assert page1["total"] == 5
    assert page1["limit"] == 2
    assert len(page1["items"]) == 2
    assert len(page2["items"]) == 2
    assert {j["id"] for j in page1["items"]}.isdisjoint(
        {j["id"] for j in page2["items"]}
    )


def test_admin_list_status_filter(
    client_factory,  # type: ignore[no-untyped-def]
    auth_header: dict[str, str],
) -> None:
    client, queue = client_factory()
    _seed_jobs(queue)
    with client:
        client.get("/admin/jobs", headers=auth_header)  # trigger lifespan
        _run(_seed_and_run(queue))
        failed = client.get("/admin/jobs?status=failed", headers=auth_header).json()
        succeeded = client.get(
            "/admin/jobs?status=succeeded", headers=auth_header
        ).json()
    assert failed["total"] == 1
    assert failed["items"][0]["status"] == "failed"
    assert succeeded["total"] == 1
    assert succeeded["items"][0]["status"] == "succeeded"


def test_admin_list_name_filter(
    client_factory,  # type: ignore[no-untyped-def]
    auth_header: dict[str, str],
) -> None:
    client, queue = client_factory()
    _seed_jobs(queue)
    with client:
        client.get("/admin/jobs", headers=auth_header)
        _run(_seed_and_run(queue))
        only_welcome = client.get(
            "/admin/jobs?name=send_welcome_email", headers=auth_header
        ).json()
        only_explode = client.get(
            "/admin/jobs?name=explode", headers=auth_header
        ).json()
    assert all(j["name"] == "send_welcome_email" for j in only_welcome["items"])
    assert only_welcome["total"] == 2  # one succeeded, one still queued
    assert only_explode["total"] == 1


def test_admin_get_job_404_and_200(
    client_factory,  # type: ignore[no-untyped-def]
    auth_header: dict[str, str],
) -> None:
    client, queue = client_factory()
    _seed_jobs(queue)
    with client:
        # 404 path
        missing = client.get("/admin/jobs/99999", headers=auth_header)
        assert missing.status_code == 404
        # Now create a job and re-fetch.
        ids = _run(_seed_and_run(queue))
        ok = client.get(f"/admin/jobs/{ids['ok']}", headers=auth_header)
        assert ok.status_code == 200
        body = ok.json()
        assert body["id"] == ids["ok"]
        assert body["status"] == "succeeded"


def test_admin_retry_failed_job(
    client_factory,  # type: ignore[no-untyped-def]
    auth_header: dict[str, str],
) -> None:
    client, queue = client_factory()
    _seed_jobs(queue)
    with client:
        client.get("/admin/jobs", headers=auth_header)
        ids = _run(_seed_and_run(queue))
        resp = client.post(
            f"/admin/jobs/{ids['fail']}/retry", headers=auth_header
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "queued"
        # Retrying a non-failed job returns 409
        resp2 = client.post(
            f"/admin/jobs/{ids['ok']}/retry", headers=auth_header
        )
        assert resp2.status_code == 409


def test_admin_cancel_queued_job(
    client_factory,  # type: ignore[no-untyped-def]
    auth_header: dict[str, str],
) -> None:
    client, queue = client_factory()
    _seed_jobs(queue)
    with client:
        client.get("/admin/jobs", headers=auth_header)
        ids = _run(_seed_and_run(queue))
        # The still-queued job can be cancelled.
        resp = client.post(
            f"/admin/jobs/{ids['queued']}/cancel", headers=auth_header
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "cancelled"
        # The succeeded job cannot be cancelled → 409.
        resp2 = client.post(
            f"/admin/jobs/{ids['ok']}/cancel", headers=auth_header
        )
        assert resp2.status_code == 409


def test_admin_health_reflects_state(
    client_factory,  # type: ignore[no-untyped-def]
    auth_header: dict[str, str],
) -> None:
    client, queue = client_factory()
    _seed_jobs(queue)
    with client:
        # First request triggers lifespan; worker is disabled so worker_running is False.
        response = client.get("/admin/jobs/health", headers=auth_header)
        assert response.status_code == 200
        body = response.json()
        assert body["worker_running"] is False
        assert body["queued_count"] == 0
        assert body["migrations_applied"] >= 2

        # After enqueuing, queued_count goes up.
        _run(queue.enqueue("send_welcome_email", {"user_id": 7}))
        body2 = client.get("/admin/jobs/health", headers=auth_header).json()
        assert body2["queued_count"] == 1


# --------------------------------------------------------------------------
# Admin UI — static serving (20-21)
# --------------------------------------------------------------------------


_STATIC_DIR = Path(__file__).resolve().parents[1] / "fastapi" / "jobs" / "static" / "admin"


@pytest.mark.skipif(
    not (_STATIC_DIR / "index.html").exists(),
    reason="React build artifacts not present; run `npm run build` first.",
)
def test_admin_ui_index_served(
    client_factory,  # type: ignore[no-untyped-def]
) -> None:
    """The bundled React index page is reachable without auth."""
    client, _queue = client_factory()
    with client:
        response = client.get("/admin/jobs/ui/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    body = response.text
    assert 'id="root"' in body
    assert "/admin/jobs/ui/assets/" in body


@pytest.mark.skipif(
    not (_STATIC_DIR / "assets").exists(),
    reason="React build artifacts not present; run `npm run build` first.",
)
def test_admin_ui_asset_served(
    client_factory,  # type: ignore[no-untyped-def]
) -> None:
    """A hashed JS asset under /admin/jobs/ui/assets is reachable."""
    client, _queue = client_factory()
    js_files = list((_STATIC_DIR / "assets").glob("*.js"))
    assert js_files, "expected at least one .js asset in the Vite build output"
    name = js_files[0].name
    with client:
        response = client.get(f"/admin/jobs/ui/assets/{name}")
    assert response.status_code == 200
    ctype = response.headers["content-type"]
    assert "javascript" in ctype or "text" in ctype


# --------------------------------------------------------------------------
# Public API surface
# --------------------------------------------------------------------------


def test_public_imports() -> None:
    """The documented public symbols import without error."""
    from fastapi.jobs import (  # noqa: F401
        Health,
        JobList,
        JobQueue,
        JobStatus,
        UnknownTaskError,
        jobs_admin_router,
    )
    assert callable(JobQueue)
    assert callable(jobs_admin_router)
    assert Job.__name__ == "Job"
