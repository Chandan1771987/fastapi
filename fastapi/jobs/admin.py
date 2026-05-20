"""Admin router: JSON endpoints + bundled React UI.

All routes hang off ``/admin/jobs``. The UI is mounted at
``/admin/jobs/ui/`` and served from the committed Vite build under
``fastapi/jobs/static/admin/``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse

from .auth import make_admin_auth_dependency
from .models import Health, Job, JobList
from .queue import JobQueue
from .store import JobRow

_STATIC_DIR = Path(__file__).parent / "static" / "admin"


def _row_to_model(row: JobRow) -> Job:
    return Job(
        id=row.id,
        name=row.name,
        payload=row.payload,
        status=row.status,
        result=row.result,
        error=row.error,
        created_at=row.created_at,
        started_at=row.started_at,
        finished_at=row.finished_at,
    )


def jobs_admin_router(queue: JobQueue) -> APIRouter:
    """Build the admin router bound to ``queue``.

    The auth dependency captures ``queue.admin_token`` at construction
    time, so each queue's router has its own token without a global.

    Layout: the outer router has no auth and hosts the static React UI at
    ``/ui/`` (the bundle has to be loadable before the user can type a
    token). The inner sub-router holds the JSON endpoints and applies the
    bearer-auth dependency to every route.
    """
    auth = make_admin_auth_dependency(queue.admin_token)
    # Outer router has no prefix and no auth - it carries the static UI mount.
    router = APIRouter(tags=["jobs-admin"])

    # Inner router carries the JSON endpoints. The auth dependency lives at
    # the router level so route signatures stay free of an unused ``_``
    # parameter (which FastAPI would otherwise interpret as a query param).
    api = APIRouter(prefix="/admin/jobs", dependencies=[Depends(auth)])

    @api.get("/health", response_model=Health)
    async def health() -> Health:
        return Health(
            worker_running=queue.worker_running,
            queued_count=await queue.store.queued_count(),
            migrations_applied=queue.store.migrations_applied,
        )

    @api.get("", response_model=JobList)
    async def list_jobs(
        status_filter: Annotated[str | None, Query(alias="status")] = None,
        name: str | None = None,
        limit: Annotated[int, Query(ge=1, le=500)] = 25,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> JobList:
        rows, total = await queue.store.list(
            status=status_filter, name=name, limit=limit, offset=offset
        )
        return JobList(
            items=[_row_to_model(r) for r in rows],
            total=total,
            limit=limit,
            offset=offset,
        )

    @api.get("/{job_id}", response_model=Job)
    async def get_job(job_id: int) -> Job:
        row = await queue.store.get(job_id)
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"job {job_id} not found",
            )
        return _row_to_model(row)

    @api.post("/{job_id}/retry")
    async def retry_job(job_id: int) -> dict[str, int]:
        try:
            new_id = await queue.store.retry(job_id)
        except LookupError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail=str(exc)
            ) from exc
        return {"queued": new_id}

    @api.post("/{job_id}/cancel")
    async def cancel_job(job_id: int) -> dict[str, str]:
        try:
            new_status = await queue.store.cancel(job_id)
        except LookupError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail=str(exc)
            ) from exc
        return {"status": new_status}

    # Register the static-UI routes BEFORE including the JSON sub-router
    # so ``/admin/jobs/ui/`` matches them instead of being captured by the
    # ``/admin/jobs/{job_id}`` path operation. We serve via explicit
    # FileResponse routes rather than Starlette's Mount because
    # APIRouter.include_router() drops Mount routes when flattening.
    @router.get("/admin/jobs/ui/", include_in_schema=False)
    async def _ui_index() -> FileResponse:
        index = _STATIC_DIR / "index.html"
        if not index.exists():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "admin UI build is missing. Run "
                    "`cd fastapi/jobs/admin_ui && npm install && npm run build`."
                ),
            )
        return FileResponse(str(index), media_type="text/html")

    @router.get("/admin/jobs/ui/assets/{asset_name}", include_in_schema=False)
    async def _ui_asset(asset_name: str) -> FileResponse:
        # Reject anything with a path separator to defeat traversal attempts.
        if "/" in asset_name or "\\" in asset_name or ".." in asset_name:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
        candidate = _STATIC_DIR / "assets" / asset_name
        if not candidate.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
        media_type = None
        if asset_name.endswith(".js"):
            media_type = "application/javascript"
        elif asset_name.endswith(".css"):
            media_type = "text/css"
        elif asset_name.endswith(".map"):
            media_type = "application/json"
        return FileResponse(str(candidate), media_type=media_type)

    router.include_router(api)
    return router
