"""Async SQLite persistence layer for the jobs queue.

All writes are serialized through a single :class:`asyncio.Lock` so the
admin endpoints and the worker do not compete for the SQLite writer. The
``UPDATE ... WHERE status='queued'`` claim is the only mechanism preventing
double-processing - never update status without that guard.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, NamedTuple

import aiosqlite

from .config import sqlite_path_from_url
from .migrations import apply_migrations, count_applied


def _now() -> str:
    """Return an ISO-8601 UTC timestamp string with microsecond precision."""
    return datetime.now(timezone.utc).isoformat()


class JobRow(NamedTuple):
    id: int
    name: str
    payload: dict[str, Any]
    status: str
    result: dict[str, Any] | None
    error: str | None
    created_at: str
    started_at: str | None
    finished_at: str | None


def _row_to_job(row: aiosqlite.Row) -> JobRow:
    return JobRow(
        id=row["id"],
        name=row["name"],
        payload=json.loads(row["payload"]) if row["payload"] else {},
        status=row["status"],
        result=json.loads(row["result"]) if row["result"] else None,
        error=row["error"],
        created_at=row["created_at"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
    )


class JobStore:
    """SQLite-backed job store.

    Owns a single :class:`aiosqlite.Connection` for serialization. The
    write lock guards every mutation, including the worker's claim query.
    """

    def __init__(self, database_url: str) -> None:
        self._path = sqlite_path_from_url(database_url)
        self._connection: aiosqlite.Connection | None = None
        self._write_lock = asyncio.Lock()
        self._migrations_applied = 0

    async def connect(self) -> None:
        if self._connection is not None:
            return
        self._connection = await aiosqlite.connect(self._path)
        self._connection.row_factory = aiosqlite.Row
        await self._connection.execute("PRAGMA journal_mode=WAL")
        await self._connection.execute("PRAGMA foreign_keys=ON")
        async with self._write_lock:
            await apply_migrations(self._connection)
            self._migrations_applied = await count_applied(self._connection)

    async def close(self) -> None:
        if self._connection is not None:
            await self._connection.close()
            self._connection = None

    @property
    def migrations_applied(self) -> int:
        return self._migrations_applied

    def _conn(self) -> aiosqlite.Connection:
        if self._connection is None:
            raise RuntimeError("JobStore is not connected; call connect() first")
        return self._connection

    async def enqueue(self, name: str, payload: dict[str, Any]) -> int:
        """Insert a new job in ``queued`` state and return its id."""
        async with self._write_lock:
            cursor = await self._conn().execute(
                """
                INSERT INTO jobs (name, payload, status, created_at)
                VALUES (?, ?, 'queued', ?)
                """,
                (name, json.dumps(payload), _now()),
            )
            await self._conn().commit()
            job_id = cursor.lastrowid
            await cursor.close()
        if job_id is None:
            raise RuntimeError("Failed to insert job: no row id returned")
        return int(job_id)

    async def claim_next(self) -> JobRow | None:
        """Atomically transition the oldest queued job to ``running``.

        Uses the guarded update so concurrent claimants do not double-claim.
        """
        async with self._write_lock:
            cursor = await self._conn().execute(
                "SELECT id FROM jobs WHERE status='queued' ORDER BY id ASC LIMIT 1"
            )
            row = await cursor.fetchone()
            await cursor.close()
            if row is None:
                return None
            job_id = row["id"]
            started = _now()
            cursor = await self._conn().execute(
                """
                UPDATE jobs
                SET status='running', started_at=?
                WHERE id=? AND status='queued'
                """,
                (started, job_id),
            )
            if cursor.rowcount != 1:
                await cursor.close()
                return None
            await self._conn().commit()
            await cursor.close()
            return await self._get_locked(job_id)

    async def mark_succeeded(self, job_id: int, result: dict[str, Any]) -> None:
        async with self._write_lock:
            await self._conn().execute(
                """
                UPDATE jobs
                SET status='succeeded', result=?, finished_at=?
                WHERE id=?
                """,
                (json.dumps(result), _now(), job_id),
            )
            await self._conn().commit()

    async def mark_failed(self, job_id: int, error: str) -> None:
        async with self._write_lock:
            await self._conn().execute(
                """
                UPDATE jobs
                SET status='failed', error=?, finished_at=?
                WHERE id=?
                """,
                (error, _now(), job_id),
            )
            await self._conn().commit()

    async def get(self, job_id: int) -> JobRow | None:
        async with self._write_lock:
            return await self._get_locked(job_id)

    async def _get_locked(self, job_id: int) -> JobRow | None:
        cursor = await self._conn().execute(
            "SELECT * FROM jobs WHERE id=?", (job_id,)
        )
        row = await cursor.fetchone()
        await cursor.close()
        if row is None:
            return None
        return _row_to_job(row)

    async def list(
        self,
        *,
        status: str | None = None,
        name: str | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> tuple[list[JobRow], int]:
        """Return (rows, total_count) for the given filters."""
        clauses: list[str] = []
        params: list[Any] = []
        if status is not None:
            clauses.append("status=?")
            params.append(status)
        if name is not None:
            clauses.append("name=?")
            params.append(name)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        async with self._write_lock:
            cursor = await self._conn().execute(
                f"SELECT COUNT(*) AS n FROM jobs{where}", tuple(params)
            )
            count_row = await cursor.fetchone()
            await cursor.close()
            total = int(count_row["n"]) if count_row else 0
            cursor = await self._conn().execute(
                f"SELECT * FROM jobs{where} "
                "ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                (*params, limit, offset),
            )
            rows = await cursor.fetchall()
            await cursor.close()
        return [_row_to_job(r) for r in rows], total

    async def cancel(self, job_id: int) -> str:
        """Cancel a queued job. Returns the new status.

        Raises :class:`LookupError` if the job does not exist. Raises
        :class:`ValueError` if the job is not in ``queued`` state - the
        admin API maps this to 409.
        """
        async with self._write_lock:
            existing = await self._get_locked(job_id)
            if existing is None:
                raise LookupError(f"job {job_id} not found")
            if existing.status != "queued":
                raise ValueError(
                    f"job {job_id} is in status {existing.status!r}, not queued"
                )
            await self._conn().execute(
                """
                UPDATE jobs
                SET status='cancelled', finished_at=?
                WHERE id=? AND status='queued'
                """,
                (_now(), job_id),
            )
            await self._conn().commit()
        return "cancelled"

    async def retry(self, job_id: int) -> int:
        """Re-enqueue a failed job as a new row. Returns the new job id.

        We insert a fresh row rather than mutating the failed one - that
        preserves the audit trail of the prior failure.
        """
        async with self._write_lock:
            existing = await self._get_locked(job_id)
            if existing is None:
                raise LookupError(f"job {job_id} not found")
            if existing.status != "failed":
                raise ValueError(
                    f"job {job_id} is in status {existing.status!r}, not failed"
                )
            cursor = await self._conn().execute(
                """
                INSERT INTO jobs (name, payload, status, created_at)
                VALUES (?, ?, 'queued', ?)
                """,
                (existing.name, json.dumps(existing.payload), _now()),
            )
            await self._conn().commit()
            new_id = cursor.lastrowid
            await cursor.close()
        if new_id is None:
            raise RuntimeError("Failed to insert retried job: no row id returned")
        return int(new_id)

    async def queued_count(self) -> int:
        async with self._write_lock:
            cursor = await self._conn().execute(
                "SELECT COUNT(*) AS n FROM jobs WHERE status='queued'"
            )
            row = await cursor.fetchone()
            await cursor.close()
        return int(row["n"]) if row else 0
