"""Versioned SQL migrations for fastapi.jobs.

The ``.sql`` files in this package are the actual migrations; the runner that
discovers and applies them lives in :mod:`fastapi.jobs.migrations.runner`.
Public symbols are re-exported here so callers can simply
``from fastapi.jobs.migrations import apply_pending``.
"""

from .runner import (
    APPLIED_TABLE,
    applied_count,
    applied_versions,
    apply_pending,
    discover_migrations,
    migrations_dir,
)

__all__ = [
    "APPLIED_TABLE",
    "apply_pending",
    "applied_count",
    "applied_versions",
    "discover_migrations",
    "migrations_dir",
]
