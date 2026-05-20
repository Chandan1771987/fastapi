"""Admin router: JSON endpoints + the bundled React UI.

All routes mount under ``/admin/jobs``. The JSON API lives at the router
root; the static React build is served from ``/admin/jobs/ui/``.

Auth is attached as a per-route dependency on each JSON endpoint rather than
at router level so the static UI mount (a Starlette ``Mount`` sub-app, which
inherits router-level dependencies) remains publicly reachable. The browser
must fetch the UI before the user has any way to type the token — gating it
behind the bearer would make sign-in impossible.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, get_args

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response

from .auth import make_require_admin
from .models import Health, Job, JobList, JobStatus
from .queue import JobQueue

_STATIC_DIR = Path(__file__).parent / "static" / "admin"
_VALID_STATUSES: tuple[str, ...] = get_args(JobStatus)


def jobs_admin_router(queue: JobQueue) -> APIRouter:
    """Build the admin router bound to ``queue``."""
    require_admin = make_require_admin(queue)
    router = APIRouter(prefix="/admin/jobs", tags=["jobs-admin"])

    @router.get("/health", response_model=Health)
    async def health(auth: bool = Depends(require_admin)) -> Health:
        del auth
        return Health(
            worker_running=queue.worker_running,
            queued_count=await queue.store.count_queued(),
            migrations_applied=queue.store.migrations_applied,
        )

    @router.get("", response_model=JobList)
    async def list_jobs(
        status: Annotated[str | None, Query()] = None,
        name: Annotated[str | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=500)] = 25,
        offset: Annotated[int, Query(ge=0)] = 0,
        auth: bool = Depends(require_admin),
    ) -> JobList:
        del auth
        if status is not None and status not in _VALID_STATUSES:
            raise HTTPException(
                status_code=400,
                detail=f"invalid status filter; must be one of {_VALID_STATUSES}",
            )
        items, total = await queue.store.list(
            status=status,  # type: ignore[arg-type]
            name=name,
            limit=limit,
            offset=offset,
        )
        return JobList(items=items, total=total, limit=limit, offset=offset)

    @router.get("/{job_id}", response_model=Job)
    async def get_job(job_id: int, auth: bool = Depends(require_admin)) -> Job:
        del auth
        job = await queue.store.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="job not found")
        return job

    @router.post("/{job_id}/retry", response_model=Job)
    async def retry_job(
        job_id: int, auth: bool = Depends(require_admin)
    ) -> Job:
        del auth
        job = await queue.store.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="job not found")
        if job.status != "failed":
            raise HTTPException(
                status_code=409,
                detail=f"cannot retry job in status {job.status!r}; "
                "only 'failed' jobs may be retried",
            )
        ok = await queue.store.retry(job_id)
        if not ok:
            raise HTTPException(
                status_code=409, detail="job changed state; retry not applied"
            )
        refreshed = await queue.store.get(job_id)
        assert refreshed is not None
        return refreshed

    @router.post("/{job_id}/cancel", response_model=Job)
    async def cancel_job(
        job_id: int, auth: bool = Depends(require_admin)
    ) -> Job:
        del auth
        job = await queue.store.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="job not found")
        if job.status != "queued":
            raise HTTPException(
                status_code=409,
                detail=f"cannot cancel job in status {job.status!r}; "
                "only 'queued' jobs may be cancelled",
            )
        ok = await queue.store.cancel(job_id)
        if not ok:
            raise HTTPException(
                status_code=409, detail="job changed state; cancel not applied"
            )
        refreshed = await queue.store.get(job_id)
        assert refreshed is not None
        return refreshed

    # Static UI: served via explicit path routes rather than a Mount because
    # APIRouter.include_router does not propagate Starlette Mount routes onto
    # the parent app. These routes are deliberately public — the browser must
    # fetch them before the user can type the token. The auth boundary is the
    # JSON endpoints above.
    if _STATIC_DIR.is_dir() and (_STATIC_DIR / "index.html").exists():
        _register_ui_routes(router)

    return router


def _register_ui_routes(router: APIRouter) -> None:
    """Wire ``/ui/`` and ``/ui/{path}`` to serve the bundled React build."""

    index_path = _STATIC_DIR / "index.html"

    @router.get("/ui", include_in_schema=False)
    @router.get("/ui/", include_in_schema=False)
    async def ui_index() -> FileResponse:
        return FileResponse(str(index_path), media_type="text/html")

    @router.get("/ui/{file_path:path}", include_in_schema=False)
    async def ui_asset(file_path: str) -> Response:
        # Resolve against the static dir and reject path traversal attempts.
        # ``Path.resolve`` is sync but the file set is small and cached by the OS.
        candidate = (_STATIC_DIR / file_path).resolve()
        try:
            candidate.relative_to(_STATIC_DIR.resolve())
        except ValueError as exc:
            raise HTTPException(status_code=404, detail="not found") from exc
        if not candidate.is_file():
            # SPA fallback: any unknown path returns index.html so client-side
            # routing keeps working.
            return FileResponse(str(index_path), media_type="text/html")
        return FileResponse(str(candidate))
