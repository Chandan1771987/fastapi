"""Environment-variable configuration for the jobs module.

The admin token is fail-closed: when unset or empty, queue.start() raises so
that no production process silently boots with an unauthenticated admin
surface.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

ADMIN_TOKEN_ENV = "FASTAPI_JOBS_ADMIN_TOKEN"
DB_URL_ENV = "FASTAPI_JOBS_DB_URL"
POLL_MS_ENV = "FASTAPI_JOBS_POLL_MS"

DEFAULT_DB_URL = "sqlite+aiosqlite:///./jobs.db"
DEFAULT_POLL_MS = 500


@dataclass(frozen=True)
class JobsConfig:
    """Resolved configuration for a JobQueue instance."""

    database_url: str
    poll_ms: int
    admin_token: str

    @classmethod
    def from_env(
        cls,
        database_url: str | None = None,
        poll_ms: int | None = None,
        admin_token: str | None = None,
    ) -> JobsConfig:
        resolved_url = database_url or os.environ.get(DB_URL_ENV, DEFAULT_DB_URL)
        if poll_ms is None:
            env_poll = os.environ.get(POLL_MS_ENV)
            resolved_poll = int(env_poll) if env_poll else DEFAULT_POLL_MS
        else:
            resolved_poll = poll_ms
        resolved_token = admin_token or os.environ.get(ADMIN_TOKEN_ENV, "")
        return cls(
            database_url=resolved_url,
            poll_ms=resolved_poll,
            admin_token=resolved_token,
        )


def sqlite_path_from_url(database_url: str) -> str:
    """Extract the on-disk path from a sqlite+aiosqlite URL.

    Accepts the SQLAlchemy-style ``sqlite+aiosqlite:///path`` form. Returns
    ``:memory:`` for an in-memory database. A bare path is treated as-is so
    tests can pass a tmp file directly.
    """
    prefix = "sqlite+aiosqlite:///"
    alt_prefix = "sqlite:///"
    if database_url.startswith(prefix):
        return database_url[len(prefix) :] or ":memory:"
    if database_url.startswith(alt_prefix):
        return database_url[len(alt_prefix) :] or ":memory:"
    return database_url
