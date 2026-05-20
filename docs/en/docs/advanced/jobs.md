# Background Job Queue with Admin UI

`fastapi.jobs` provides a small, persistent background job queue with an
auth-protected admin JSON API and a bundled React monitoring UI.

Use it when you need to push work out of the request/response cycle
(send an email, run a report, hit a slow third-party API) without pulling
in a full task broker. Storage is local SQLite; one async worker per
process consumes the queue.

## Quick start

Register tasks, start the queue on app startup, and include the admin
router:

```python
import os

from fastapi import FastAPI
from fastapi.jobs import JobQueue, jobs_admin_router

app = FastAPI()
queue = JobQueue(
    database_url=os.environ.get(
        "FASTAPI_JOBS_DB_URL",
        "sqlite+aiosqlite:///./jobs.db",
    ),
)


@queue.task("send_welcome_email")
async def send_welcome_email(payload: dict) -> dict:
    user_id = payload["user_id"]
    # ... call the email provider ...
    return {"sent_to": user_id}


@app.on_event("startup")
async def _start() -> None:
    await queue.start()


@app.on_event("shutdown")
async def _stop() -> None:
    await queue.stop()


app.include_router(jobs_admin_router(queue))


@app.post("/signup")
async def signup(user_id: int) -> dict:
    job_id = await queue.enqueue("send_welcome_email", {"user_id": user_id})
    return {"queued": job_id}
```

Set the admin token before booting:

```bash
export FASTAPI_JOBS_ADMIN_TOKEN=$(openssl rand -hex 32)
uvicorn myapp:app
```

If `FASTAPI_JOBS_ADMIN_TOKEN` is unset (or empty), `queue.start()` raises
a `RuntimeError`. The admin surface is fail-closed by design — production
must never silently boot without authentication.

## Environment variables

| Variable                  | Default                                  | Purpose                              |
| ------------------------- | ---------------------------------------- | ------------------------------------ |
| `FASTAPI_JOBS_ADMIN_TOKEN` | _(required)_                             | Bearer token for the admin API.     |
| `FASTAPI_JOBS_DB_URL`     | `sqlite+aiosqlite:///./jobs.db`           | SQLite database URL.                |
| `FASTAPI_JOBS_POLL_MS`    | `500`                                    | Worker idle-poll interval (ms).     |

## Admin JSON API

All endpoints require `Authorization: Bearer <token>`. Missing or wrong
tokens return `401 Unauthorized` (we deliberately do not distinguish
the two so a caller cannot tell whether a structurally valid token was
rejected).

| Method | Path                              | Purpose                                                       |
| ------ | --------------------------------- | ------------------------------------------------------------- |
| `GET`  | `/admin/jobs/health`              | `{ worker_running, queued_count, migrations_applied }`        |
| `GET`  | `/admin/jobs`                     | List jobs; filters: `status`, `name`; pagination: `limit`, `offset` |
| `GET`  | `/admin/jobs/{id}`                | Single job detail; 404 on missing                             |
| `POST` | `/admin/jobs/{id}/retry`          | Re-enqueue a `failed` job; 409 on non-failed                  |
| `POST` | `/admin/jobs/{id}/cancel`         | Cancel a `queued` job; 409 on running/terminal                |

## Admin UI

The React monitoring UI is bundled into the package and mounted at
`/admin/jobs/ui/`. Operators visit that path, paste the admin token
(stored in `sessionStorage` — cleared when the tab closes), and see a
dashboard polling jobs every 5 seconds.

The UI source lives under `fastapi/jobs/admin_ui/`. To rebuild:

```bash
cd fastapi/jobs/admin_ui
npm install
npm run build
```

The build is committed under `fastapi/jobs/static/admin/` so the package
ships UI-included.

## Security

The bearer-token check is intended for **non-public deployments only**.

- The admin endpoints must remain behind a trusted boundary — a private
  network, a VPN, or an authenticating reverse proxy. They are not
  designed to be exposed directly to the public internet.
- Token comparison uses `hmac.compare_digest` to avoid timing oracles.
- The admin token is provided by the operator via the environment.
  It is **never** logged, echoed in error messages, or embedded in the
  React bundle. The browser stores it in `sessionStorage`, scoped to the
  open tab.
- All backend-provided strings (job names, error messages) flow through
  React's default text rendering, which escapes content. We never call
  `dangerouslySetInnerHTML` on user-controlled data — replacing that
  rule would re-introduce XSS via job names.
- For production workloads, replace this with a real identity provider
  (OAuth2/OIDC behind an authenticating proxy, mTLS, or an SSO gateway).
  The bearer-token model here is a sufficient baseline for staging and
  small internal tools, not for a public admin endpoint.

## Operational notes

- **Single worker per process.** One asyncio task polls and runs jobs
  sequentially. To scale, run more processes — each with its own SQLite
  database, or share a database via a network filesystem (the
  guarded-`UPDATE` claim prevents double-processing).
- **Atomic claim.** `queued → running` is a guarded `UPDATE ... WHERE
  status='queued'`. A second worker (or a restart mid-run) cannot
  double-process a job.
- **Crashed `running` jobs.** If a process is killed while a job is
  running, the row stays in `running` after restart. Reclaiming is out
  of scope for this module — operators must transition stuck rows
  manually (or, in code, query and mark them `failed`).
- **Migrations.** Versioned `.sql` files under
  `fastapi/jobs/migrations/`. Applied in lexical order on
  `queue.start()` and recorded in `_migrations_applied`. Never re-applied.
- **Unknown task names.** `enqueue()` raises `UnknownTaskError`
  immediately rather than letting the worker mark the job failed. This
  surfaces misconfiguration at the call site.
