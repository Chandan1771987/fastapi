"""Versioned SQL migration runner.

Migrations are plain ``.sql`` files in the ``migrations/`` directory next to
this module. Filenames must start with an integer version, e.g. ``0001_x.sql``.
Versions are recorded in ``_migrations_applied`` and never re-applied.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

import aiosqlite

_MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_VERSION_RE = re.compile(r"^(\d+)_.*\.sql$")


class Migration(NamedTuple):
    version: int
    name: str
    sql: str


def discover_migrations(directory: Path = _MIGRATIONS_DIR) -> list[Migration]:
    """Return all on-disk migrations, sorted ascending by integer version."""
    entries: list[Migration] = []
    for path in sorted(directory.iterdir()):
        match = _VERSION_RE.match(path.name)
        if not match:
            continue
        entries.append(
            Migration(
                version=int(match.group(1)),
                name=path.name,
                sql=path.read_text(encoding="utf-8"),
            )
        )
    entries.sort(key=lambda m: m.version)
    return entries


async def apply_migrations(connection: aiosqlite.Connection) -> int:
    """Apply any not-yet-applied migrations. Returns the count applied now."""
    await connection.execute(
        """
        CREATE TABLE IF NOT EXISTS _migrations_applied (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL
        )
        """
    )
    await connection.commit()

    cursor = await connection.execute(
        "SELECT version FROM _migrations_applied ORDER BY version"
    )
    rows = await cursor.fetchall()
    await cursor.close()
    already_applied = {row[0] for row in rows}

    pending = [m for m in discover_migrations() if m.version not in already_applied]
    for migration in pending:
        await connection.executescript(migration.sql)
        await connection.execute(
            "INSERT INTO _migrations_applied (version, applied_at) VALUES (?, ?)",
            (migration.version, datetime.now(timezone.utc).isoformat()),
        )
        await connection.commit()
    return len(pending)


async def count_applied(connection: aiosqlite.Connection) -> int:
    cursor = await connection.execute("SELECT COUNT(*) FROM _migrations_applied")
    row = await cursor.fetchone()
    await cursor.close()
    return int(row[0]) if row else 0
