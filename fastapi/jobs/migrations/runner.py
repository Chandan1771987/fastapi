"""Versioned SQL migration runner.

Migrations are plain ``.sql`` files in :mod:`fastapi.jobs.migrations`. Each
file's integer prefix (``0001_``, ``0002_``, ...) defines its version. On
:meth:`fastapi.jobs.queue.JobQueue.start` the runner applies every file whose
version is not yet recorded in ``_migrations_applied``, in lexical order.

Migrations are **never re-applied**: the version row is the source of truth.
"""

from __future__ import annotations

import datetime as _dt
from importlib import resources
from pathlib import Path

import aiosqlite

MIGRATIONS_PACKAGE = "fastapi.jobs.migrations"
APPLIED_TABLE = "_migrations_applied"


def _utcnow_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _parse_version(filename: str) -> int:
    prefix = filename.split("_", 1)[0]
    return int(prefix)


def discover_migrations() -> list[tuple[int, str, str]]:
    """Return ``[(version, filename, sql), ...]`` sorted by version.

    Uses :mod:`importlib.resources` so packaging via PDM/pip continues to work
    once the SQL files are inside an installed wheel.
    """
    files = resources.files(MIGRATIONS_PACKAGE)
    out: list[tuple[int, str, str]] = []
    for entry in files.iterdir():
        name = entry.name
        if not name.endswith(".sql"):
            continue
        sql = entry.read_text(encoding="utf-8")
        out.append((_parse_version(name), name, sql))
    out.sort(key=lambda triple: triple[0])
    return out


async def _ensure_applied_table(conn: aiosqlite.Connection) -> None:
    await conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {APPLIED_TABLE} (
            version    INTEGER PRIMARY KEY,
            applied_at TEXT    NOT NULL
        )
        """
    )


async def applied_versions(conn: aiosqlite.Connection) -> set[int]:
    await _ensure_applied_table(conn)
    cur = await conn.execute(f"SELECT version FROM {APPLIED_TABLE}")
    rows = await cur.fetchall()
    await cur.close()
    return {int(row[0]) for row in rows}


async def applied_count(conn: aiosqlite.Connection) -> int:
    await _ensure_applied_table(conn)
    cur = await conn.execute(f"SELECT COUNT(*) FROM {APPLIED_TABLE}")
    row = await cur.fetchone()
    await cur.close()
    assert row is not None
    return int(row[0])


async def apply_pending(conn: aiosqlite.Connection) -> int:
    """Apply every migration not yet recorded. Returns the number applied."""
    await _ensure_applied_table(conn)
    seen = await applied_versions(conn)
    applied_now = 0
    for version, _name, sql in discover_migrations():
        if version in seen:
            continue
        # Each .sql file may contain multiple statements; executescript handles that.
        await conn.executescript(sql)
        await conn.execute(
            f"INSERT INTO {APPLIED_TABLE} (version, applied_at) VALUES (?, ?)",
            (version, _utcnow_iso()),
        )
        await conn.commit()
        applied_now += 1
    return applied_now


def migrations_dir() -> Path:
    """Filesystem path to the migrations directory (for debugging/tests)."""
    files = resources.files(MIGRATIONS_PACKAGE)
    return Path(str(files))
