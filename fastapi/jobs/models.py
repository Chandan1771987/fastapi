"""Pydantic models exposed by the admin JSON API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

JobStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]


class Job(BaseModel):
    """A single job row, as returned by the admin API."""

    id: int
    name: str
    payload: dict[str, Any] = Field(default_factory=dict)
    status: JobStatus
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
    """Operational snapshot returned by ``/admin/jobs/health``."""

    worker_running: bool
    queued_count: int
    migrations_applied: int
