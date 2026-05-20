"""Environment-variable configuration for fastapi.jobs.

All settings are read at construction time; nothing here mutates state on
import. The admin token is checked for presence at ``JobQueue.start()`` to
fail-closed when an operator forgets to set it.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_POLL_MS = 500
DEFAULT_DATABASE_URL = "sqlite+aiosqlite:///./jobs.db"
ADMIN_TOKEN_ENV = "FASTAPI_JOBS_ADMIN_TOKEN"
POLL_MS_ENV = "FASTAPI_JOBS_POLL_MS"
DATABASE_URL_ENV = "FASTAPI_JOBS_DB_URL"


@dataclass(frozen=True)
class JobsConfig:
    """Resolved configuration values for a :class:`JobQueue`."""

    database_url: str
    poll_ms: int

    @property
    def sqlite_path(self) -> str:
        """Path component of an ``sqlite+aiosqlite://`` URL, or ``:memory:``."""
        url = self.database_url
        prefix = "sqlite+aiosqlite:///"
        if url.startswith(prefix):
            return url[len(prefix):]
        if url == "sqlite+aiosqlite:///:memory:" or url.endswith(":memory:"):
            return ":memory:"
        if url.startswith("sqlite:///"):
            return url[len("sqlite:///"):]
        # Plain path fallback
        return url


def resolve_config(
    database_url: str | None = None,
    poll_ms: int | None = None,
) -> JobsConfig:
    """Resolve config from explicit args, falling back to env vars then defaults."""
    resolved_url = database_url or os.environ.get(DATABASE_URL_ENV) or DEFAULT_DATABASE_URL
    if poll_ms is None:
        env_poll = os.environ.get(POLL_MS_ENV)
        resolved_poll = int(env_poll) if env_poll else DEFAULT_POLL_MS
    else:
        resolved_poll = poll_ms
    return JobsConfig(database_url=resolved_url, poll_ms=resolved_poll)


def read_admin_token() -> str:
    """Return the admin token from the environment, or raise if unset/empty.

    Called from ``JobQueue.start()`` so that misconfigured production
    deployments fail loudly at startup instead of silently exposing an
    unauthenticated admin surface.
    """
    token = os.environ.get(ADMIN_TOKEN_ENV, "")
    if not token:
        raise RuntimeError(
            f"{ADMIN_TOKEN_ENV} is not set. fastapi.jobs refuses to start without "
            "an admin token; set it to a long random secret before launching the "
            "application (e.g. `export "
            f"{ADMIN_TOKEN_ENV}=$(openssl rand -hex 32)`)."
        )
    return token
