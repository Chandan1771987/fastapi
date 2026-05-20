"""Bearer-token admin auth.

Uses FastAPI's :class:`HTTPBearer` and a constant-time comparison so token
verification is not subject to a timing oracle. Both missing and wrong
tokens return 401 - we deliberately do not distinguish them in the response,
so a caller cannot tell whether a structurally valid token was rejected.
"""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_bearer_scheme = HTTPBearer(auto_error=False, scheme_name="JobsAdminBearer")


def make_admin_auth_dependency(expected_token: str):  # type: ignore[no-untyped-def]
    """Build a dependency that validates the admin bearer token.

    The token is captured at router-construction time so the dependency
    itself has no environment coupling - tests can build queues with their
    own tokens and the auth check uses the queue's configured value.
    """

    expected_bytes = expected_token.encode("utf-8")

    async def _verify_admin_token(
        credentials: Annotated[
            HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)
        ],
    ) -> None:
        if credentials is None or not credentials.credentials:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated",
                headers={"WWW-Authenticate": "Bearer"},
            )
        provided = credentials.credentials.encode("utf-8")
        if not hmac.compare_digest(provided, expected_bytes):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated",
                headers={"WWW-Authenticate": "Bearer"},
            )

    return _verify_admin_token
