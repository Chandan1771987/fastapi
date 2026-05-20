"""Pydantic models for the admin JSON API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

JobStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]


class Job(BaseModel):
    """A single job row, as returned from the admin API."""

    id: int
    name: str
    status: JobStatus
    payload: dict[str, Any]
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None


class JobList(BaseModel):
    """A paginated list of jobs."""

    items: list[Job]
    total: int
    limit: int
    offset: int


class Health(BaseModel):
    """Health snapshot returned from ``GET /admin/jobs/health``."""

    worker_running: bool
    queued_count: int
    migrations_applied: int
