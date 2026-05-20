"""Persistent background job queue with auth-protected admin API and React UI.

See :doc:`docs/en/docs/advanced/jobs` for the usage guide.
"""

from .admin import jobs_admin_router
from .models import Health, Job, JobList, JobStatus
from .queue import JobQueue, UnknownTaskError

__all__ = [
    "Health",
    "Job",
    "JobList",
    "JobQueue",
    "JobStatus",
    "UnknownTaskError",
    "jobs_admin_router",
]
