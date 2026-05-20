"""Async SQLite persistence for fastapi.jobs.

All writes go through a single shared :class:`aiosqlite.Connection` guarded by
``asyncio.Lock`` to avoid SQLite's ``database is locked`` errors under the
concurrent admin-API + worker workload.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
from typing import Any, cast

import aiosqlite

from .migrations import APPLIED_TABLE, applied_count, apply_pending
from .models import Job, JobStatus


def utcnow_iso() -> str:
    """Return current UTC time as ISO-8601 with offset, e.g. ``...+00:00``."""
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _row_to_job(row: aiosqlite.Row) -> Job:
    payload = json.loads(row["payload"])
    result_raw = row["result"]
    result = json.loads(result_raw) if result_raw is not None else None
    return Job(
        id=int(row["id"]),
        name=str(row["name"]),
        status=cast(JobStatus, str(row["status"])),
        payload=payload,
        result=result,
        error=row["error"],
        created_at=str(row["created_at"]),
        started_at=row["started_at"],
        finished_at=row["finished_at"],
    )


class JobStore:
    """Owner of the single aiosqlite connection and all DB access."""

    def __init__(self, sqlite_path: str) -> None:
        self._sqlite_path = sqlite_path
        self._conn: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()
        self._migrations_applied = 0

    @property
    def migrations_applied(self) -> int:
        return self._migrations_applied

    async def connect(self) -> None:
        if self._conn is not None:
            return
        self._conn = await aiosqlite.connect(self._sqlite_path)
        self._conn.row_factory = aiosqlite.Row
        # Reasonable defaults; WAL avoids many "database is locked" stalls.
        await self._conn.execute("PRAGMA journal_mode = WAL")
        await self._conn.execute("PRAGMA foreign_keys = ON")
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    def _require_conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("JobStore is not connected; call connect() first.")
        return self._conn

    async def run_migrations(self) -> int:
        conn = self._require_conn()
        async with self._lock:
            await apply_pending(conn)
            self._migrations_applied = await applied_count(conn)
        return self._migrations_applied

    async def enqueue(self, name: str, payload: dict[str, Any]) -> int:
        conn = self._require_conn()
        now = utcnow_iso()
        async with self._lock:
            cur = await conn.execute(
                "INSERT INTO jobs (name, status, payload, created_at) "
                "VALUES (?, ?, ?, ?)",
                (name, "queued", json.dumps(payload), now),
            )
            await conn.commit()
            assert cur.lastrowid is not None
            job_id = int(cur.lastrowid)
            await cur.close()
        return job_id

    async def claim_next_queued(self) -> Job | None:
        """Atomically transition the oldest queued job to ``running``.

        Returns the claimed :class:`Job`, or ``None`` if no work is available.
        The atomic guarantee comes from
        ``UPDATE ... WHERE id=? AND status='queued'`` plus a ``rowcount == 1``
        check — even a second worker (which we never spawn, but which is
        possible across process restarts) cannot claim the same row twice.
        """
        conn = self._require_conn()
        async with self._lock:
            cur = await conn.execute(
                "SELECT id FROM jobs WHERE status = 'queued' "
                "ORDER BY id ASC LIMIT 1"
            )
            row = await cur.fetchone()
            await cur.close()
            if row is None:
                return None
            job_id = int(row[0])
            started_at = utcnow_iso()
            cur = await conn.execute(
                "UPDATE jobs SET status = 'running', started_at = ? "
                "WHERE id = ? AND status = 'queued'",
                (started_at, job_id),
            )
            await conn.commit()
            claimed = cur.rowcount == 1
            await cur.close()
            if not claimed:
                # Another writer beat us; retry on next poll.
                return None
            return await self._get_locked(job_id)

    async def mark_succeeded(self, job_id: int, result: dict[str, Any]) -> None:
        conn = self._require_conn()
        async with self._lock:
            await conn.execute(
                "UPDATE jobs SET status = 'succeeded', result = ?, finished_at = ? "
                "WHERE id = ?",
                (json.dumps(result), utcnow_iso(), job_id),
            )
            await conn.commit()

    async def mark_failed(self, job_id: int, error: str) -> None:
        conn = self._require_conn()
        async with self._lock:
            await conn.execute(
                "UPDATE jobs SET status = 'failed', error = ?, finished_at = ? "
                "WHERE id = ?",
                (error, utcnow_iso(), job_id),
            )
            await conn.commit()

    async def retry(self, job_id: int) -> bool:
        """Re-enqueue a failed job. Returns ``True`` if the transition fired."""
        conn = self._require_conn()
        async with self._lock:
            cur = await conn.execute(
                "UPDATE jobs SET status = 'queued', error = NULL, result = NULL, "
                "started_at = NULL, finished_at = NULL "
                "WHERE id = ? AND status = 'failed'",
                (job_id,),
            )
            await conn.commit()
            ok = cur.rowcount == 1
            await cur.close()
            return ok

    async def cancel(self, job_id: int) -> bool:
        """Cancel a queued job. Returns ``True`` if the transition fired."""
        conn = self._require_conn()
        async with self._lock:
            cur = await conn.execute(
                "UPDATE jobs SET status = 'cancelled', finished_at = ? "
                "WHERE id = ? AND status = 'queued'",
                (utcnow_iso(), job_id),
            )
            await conn.commit()
            ok = cur.rowcount == 1
            await cur.close()
            return ok

    async def get(self, job_id: int) -> Job | None:
        async with self._lock:
            return await self._get_locked(job_id)

    async def _get_locked(self, job_id: int) -> Job | None:
        conn = self._require_conn()
        cur = await conn.execute(
            "SELECT id, name, status, payload, result, error, created_at, "
            "started_at, finished_at FROM jobs WHERE id = ?",
            (job_id,),
        )
        row = await cur.fetchone()
        await cur.close()
        if row is None:
            return None
        return _row_to_job(row)

    async def list(
        self,
        *,
        status: JobStatus | None = None,
        name: str | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> tuple[list[Job], int]:
        conn = self._require_conn()
        clauses: list[str] = []
        params: list[Any] = []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if name is not None:
            clauses.append("name = ?")
            params.append(name)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""

        async with self._lock:
            cur = await conn.execute(
                f"SELECT COUNT(*) FROM jobs{where}", tuple(params)
            )
            row = await cur.fetchone()
            await cur.close()
            assert row is not None
            total = int(row[0])

            cur = await conn.execute(
                f"SELECT id, name, status, payload, result, error, created_at, "
                f"started_at, finished_at FROM jobs{where} "
                f"ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                (*params, limit, offset),
            )
            rows = await cur.fetchall()
            await cur.close()
        return [_row_to_job(r) for r in rows], total

    async def count_queued(self) -> int:
        conn = self._require_conn()
        async with self._lock:
            cur = await conn.execute(
                "SELECT COUNT(*) FROM jobs WHERE status = 'queued'"
            )
            row = await cur.fetchone()
            await cur.close()
            assert row is not None
            return int(row[0])

    async def refresh_migration_count(self) -> int:
        conn = self._require_conn()
        async with self._lock:
            cur = await conn.execute(f"SELECT COUNT(*) FROM {APPLIED_TABLE}")
            row = await cur.fetchone()
            await cur.close()
            assert row is not None
            self._migrations_applied = int(row[0])
        return self._migrations_applied
