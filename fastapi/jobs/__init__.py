"""Persistent background job queue with admin API and React UI.

Public exports:

- :class:`JobQueue` - the queue itself (task registry + worker).
- :func:`jobs_admin_router` - the auth-protected admin router builder.
- :class:`Job` - Pydantic model for a single job, as returned by the API.
"""

from .admin import jobs_admin_router as jobs_admin_router
from .models import Health as Health
from .models import Job as Job
from .models import JobList as JobList
from .queue import JobQueue as JobQueue
from .queue import UnknownTaskError as UnknownTaskError

__all__ = [
    "Health",
    "Job",
    "JobList",
    "JobQueue",
    "UnknownTaskError",
    "jobs_admin_router",
]
