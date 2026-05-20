"""Bearer-token auth dependency for the admin router."""

from __future__ import annotations

import hmac
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .queue import JobQueue

# auto_error=False so we control the 401 detail/headers and never leak
# whether the token was structurally valid.
_bearer = HTTPBearer(auto_error=False)


def make_require_admin(queue: JobQueue) -> Callable[..., bool]:
    """Return a FastAPI dependency that enforces the admin token.

    The token is compared with :func:`hmac.compare_digest` to resist timing
    attacks. A missing header, wrong scheme, or wrong token all surface as
    401 — we deliberately do **not** use 403 to avoid signalling that the
    token was structurally valid but unauthorized.
    """

    def _unauthorized() -> HTTPException:
        return HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    def require_admin(
        credentials: Annotated[
            HTTPAuthorizationCredentials | None, Depends(_bearer)
        ],
    ) -> bool:
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise _unauthorized()
        expected = queue.admin_token.encode("utf-8")
        provided = credentials.credentials.encode("utf-8")
        if not hmac.compare_digest(expected, provided):
            raise _unauthorized()
        return True

    return require_admin
