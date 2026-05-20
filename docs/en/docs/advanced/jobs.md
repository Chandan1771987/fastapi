# Background Jobs

`fastapi.jobs` ships a small, persistent background job queue with an
auth-protected admin JSON API and a bundled React monitoring UI. It is meant
for the common case where a single FastAPI process needs to defer work — send
an email, regenerate a thumbnail, kick off a webhook delivery — and operators
want a runtime view of what is happening.

The queue stores jobs in SQLite via `aiosqlite`, runs a single async worker
per process, and exposes the admin surface under `/admin/jobs`.

!!! warning "Single-process by design"
    The queue runs **one** worker task inside the FastAPI process. It is not a
    replacement for a distributed queue like Celery, RQ, or Arq. If you need
    multi-process or multi-host workers, use one of those instead.

## Quick start

```python
import os
from fastapi import FastAPI
from fastapi.jobs import JobQueue, jobs_admin_router

app = FastAPI()

queue = JobQueue(
    database_url=os.environ.get("FASTAPI_JOBS_DB_URL", "sqlite+aiosqlite:///./jobs.db"),
)


@queue.task("send_welcome_email")
async def send_welcome_email(payload: dict) -> dict:
    user_id = payload["user_id"]
    # ... call your email provider here ...
    return {"sent_to": user_id}


@app.on_event("startup")
async def _start() -> None:
    await queue.start()    # applies migrations, launches worker


@app.on_event("shutdown")
async def _stop() -> None:
    await queue.stop()     # drains the in-flight worker, closes the DB


app.include_router(jobs_admin_router(queue))


@app.post("/signup")
async def signup(user_id: int) -> dict:
    job_id = await queue.enqueue("send_welcome_email", {"user_id": user_id})
    return {"queued": job_id}
```

Before launching the app, set the admin token:

```bash
export FASTAPI_JOBS_ADMIN_TOKEN=$(openssl rand -hex 32)
uvicorn myapp:app
```

If the token is unset (or empty), `await queue.start()` raises
`RuntimeError`. This is **fail-closed** by design — production must never
silently boot with an unauthenticated admin surface.

## Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `FASTAPI_JOBS_ADMIN_TOKEN` | *(required)* | Bearer token that the admin API and React UI compare against. Generate it with `openssl rand -hex 32` and store it in your secret manager. |
| `FASTAPI_JOBS_DB_URL` | `sqlite+aiosqlite:///./jobs.db` | Connection string. SQLite is the only supported backend; the prefix is kept for forward-compatibility. |
| `FASTAPI_JOBS_POLL_MS` | `500` | How often the idle worker checks for new work, in milliseconds. |

You can also pass `database_url=` and `poll_ms=` directly to `JobQueue()` — explicit arguments win over env vars.

## Admin JSON API

All endpoints require `Authorization: Bearer <FASTAPI_JOBS_ADMIN_TOKEN>`.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/admin/jobs/health` | Returns `worker_running`, `queued_count`, and `migrations_applied`. |
| `GET` | `/admin/jobs` | Lists jobs. Query params: `status`, `name`, `limit` (default 25), `offset`. |
| `GET` | `/admin/jobs/{id}` | Returns a single job; 404 if missing. |
| `POST` | `/admin/jobs/{id}/retry` | Re-enqueues a `failed` job. 409 if the job is not in `failed` state. |
| `POST` | `/admin/jobs/{id}/cancel` | Cancels a `queued` job. 409 if the job is already running or in a terminal state. |

Missing or incorrect tokens always produce **HTTP 401** with a `WWW-Authenticate: Bearer` header. We deliberately do not differentiate "no token" from "wrong token" so an attacker cannot tell whether a token was structurally valid.

Token comparison uses `hmac.compare_digest` to resist timing attacks.

## Admin UI

Visit `/admin/jobs/ui/` in a browser. The React app prompts for the admin token, stores it in `sessionStorage` (cleared when the tab closes — **not** `localStorage`), and then polls `/admin/jobs` and `/admin/jobs/health` every 5 seconds.

You get:

- Status cards for **queued / running / succeeded / failed / cancelled** counts and a worker-liveness dot.
- A paginated, filterable jobs table (filter by status, by name).
- Per-row **Retry** (for `failed`) and **Cancel** (for `queued`) buttons that hit the JSON API.
- Automatic re-prompt on 401 — the stored token is cleared and the login screen is shown again.

The UI is bundled with the package; you do not need to run `npm` at deployment time. Asset paths reference `/admin/jobs/ui/assets/` so they resolve correctly when the API is mounted at the root.

## Unknown task names

`queue.enqueue("name", payload)` raises `fastapi.jobs.UnknownTaskError` immediately if the task name has no registered handler. This is the documented behaviour: failing at enqueue time gives the caller a clean synchronous error path, instead of silently writing a row that will fail at runtime.

## Migrations

Schema changes live as plain SQL files under `fastapi/jobs/migrations/`, named with a numeric prefix:

```
fastapi/jobs/migrations/
├── 0001_create_jobs_table.sql
└── 0002_add_status_index.sql
```

On `queue.start()` every file whose version is not yet recorded in `_migrations_applied` is applied in lexical order. Migrations are **never re-applied**: the version row is the source of truth.

## Security

The admin endpoints are protected by a single shared bearer token. That is sufficient for a one-operator development tool, but **not** for multi-tenant production deployments. Before exposing the admin surface to the open internet, take one of the following defensive steps:

- **Keep it behind a trusted boundary.** Bind your service to a private network, or expose `/admin/jobs/*` only through a VPN, bastion, or SSO-protected reverse proxy. Use your existing identity provider — Auth0, Okta, your own OIDC — to gate the perimeter.
- **Layer a real authentication scheme on top.** Mount the admin router on an inner FastAPI app that itself enforces OAuth2 / OIDC, mTLS, or another mechanism appropriate for your environment. The shared bearer is then a backstop, not the only line of defence.
- **Rotate the token aggressively.** Treat `FASTAPI_JOBS_ADMIN_TOKEN` as a production secret: store it in your secret manager, rotate it on a schedule, and audit access.
- **Never log it.** The library does not log the token. If you add your own logging around the admin router, make sure it never records the value of the `Authorization` header.

The library deliberately keeps the auth dependency minimal so it composes with whatever you already have. It is not a replacement for a real IdP.

## Crashed `running` jobs

If the process is killed while a job is mid-execution, its row stays in `running` state — there is no lease-reclamation logic. Operators must manually move stuck rows back to `queued`:

```sql
UPDATE jobs
SET status = 'queued', started_at = NULL
WHERE status = 'running' AND started_at < datetime('now', '-1 hour');
```

A lease-reclaim worker is out of scope for this module. If you need it, run a separate scheduled task or use a real distributed queue.

## What's out of scope

- Multi-process or distributed workers.
- Cron / scheduled jobs.
- Retry-with-backoff. The `retry` endpoint is a one-shot manual re-enqueue.
- WebSockets / SSE push. The UI polls.
- Per-job priorities or timeouts.
