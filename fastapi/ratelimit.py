"""Token-bucket rate limiting for FastAPI.

This module provides a first-party, dependency-injectable token-bucket rate
limiter that can be attached to any path operation via `Depends()`.

Example:
    ```python
    from fastapi import FastAPI, Depends
    from fastapi.ratelimit import RateLimiter, InMemoryBucketStore

    app = FastAPI()
    limiter = RateLimiter(rate=10, per_seconds=1, store=InMemoryBucketStore())

    @app.get("/items", dependencies=[Depends(limiter)])
    async def list_items():
        return []
    ```

Example with a custom async key function:
    ```python
    from fastapi import FastAPI, Depends, Request
    from fastapi.ratelimit import RateLimiter, InMemoryBucketStore

    app = FastAPI()

    async def key_by_user(request: Request) -> str:
        return request.headers.get("x-user-id", "anonymous")

    limiter = RateLimiter(
        rate=5,
        per_seconds=1,
        store=InMemoryBucketStore(),
        key_func=key_by_user,
    )

    @app.get("/profile", dependencies=[Depends(limiter)])
    async def profile():
        return {"ok": True}
    ```
"""

from __future__ import annotations

import asyncio
import inspect
import math
import time
from collections.abc import Awaitable, Callable

from fastapi import HTTPException
from starlette.requests import Request
from starlette.status import HTTP_429_TOO_MANY_REQUESTS

__all__ = [
    "BucketStore",
    "InMemoryBucketStore",
    "RateLimiter",
]

KeyFunc = Callable[[Request], "str | Awaitable[str]"]
Clock = Callable[[], float]


class BucketStore:
    """Abstract storage for token-bucket state.

    Implementations must be safe to use concurrently. The store is responsible
    for atomically reading and updating the (tokens, last_refill) state for a
    given key.

    Implement `take` for a custom backend (e.g. Redis). The default
    `InMemoryBucketStore` uses an `asyncio.Lock` per process.
    """

    async def take(
        self,
        key: str,
        capacity: float,
        refill_rate: float,
        clock: Clock,
    ) -> tuple[bool, float]:
        """Attempt to consume one token from the bucket identified by `key`.

        Returns a tuple `(allowed, retry_after)`:

        - `allowed` is `True` if a token was taken and the request may proceed.
        - `retry_after` is the number of seconds the caller should wait before
          retrying. When `allowed` is `True` this value is `0.0`.

        Arguments:
            key: the bucket identifier.
            capacity: maximum number of tokens the bucket can hold.
            refill_rate: tokens added per second.
            clock: monotonic clock callable returning seconds.
        """
        raise NotImplementedError  # pragma: no cover


class InMemoryBucketStore(BucketStore):
    """In-process token-bucket storage backed by an `asyncio.Lock`.

    Each key maps to a `(tokens, last_refill)` tuple. State is held in a single
    dict; the same lock guards all keys, which is sufficient for typical
    single-process FastAPI deployments and keeps the implementation simple.
    """

    def __init__(self) -> None:
        self._state: dict[str, tuple[float, float]] = {}
        self._lock: asyncio.Lock = asyncio.Lock()

    async def take(
        self,
        key: str,
        capacity: float,
        refill_rate: float,
        clock: Clock,
    ) -> tuple[bool, float]:
        async with self._lock:
            now = clock()
            tokens, last = self._state.get(key, (capacity, now))
            elapsed = max(0.0, now - last)
            tokens = min(capacity, tokens + elapsed * refill_rate)
            if tokens >= 1.0:
                tokens -= 1.0
                self._state[key] = (tokens, now)
                return True, 0.0
            missing = 1.0 - tokens
            retry_after = missing / refill_rate if refill_rate > 0 else float("inf")
            self._state[key] = (tokens, now)
            return False, retry_after


async def _default_key_func(request: Request) -> str:
    client = request.client
    if client is None or not client.host:
        return "__no_client__"
    return client.host


class RateLimiter:
    """A token-bucket rate-limit dependency.

    Attach to a path operation via `Depends()`:

    ```python
    limiter = RateLimiter(rate=10, per_seconds=1, store=InMemoryBucketStore())

    @app.get("/", dependencies=[Depends(limiter)])
    async def root():
        return {"ok": True}
    ```

    On each request the limiter computes the bucket key (by default the
    client's IP), refills the bucket based on elapsed monotonic time, and
    either lets the request through or raises an `HTTPException` with status
    `429` and a `Retry-After` header rounded up to the next whole second.

    Arguments:
        rate: number of requests allowed per `per_seconds`. Must be > 0.
        per_seconds: window length, in seconds. Must be > 0.
        store: bucket storage backend. Defaults to a new `InMemoryBucketStore`.
        key_func: callable mapping a `Request` to a string key. May be sync or
            async. Defaults to keying by `request.client.host`.
        message: detail string for the 429 response body.
        capacity: maximum tokens (burst size). Defaults to `rate`.

    Assumptions:
        - When `request.client` is `None` (e.g. behind some proxies or in tests
          without a transport), the default `key_func` returns the sentinel
          `"__no_client__"` so behavior is deterministic. Supply a custom
          `key_func` for production setups where the real client is sourced
          from a trusted header.
    """

    def __init__(
        self,
        *,
        rate: int,
        per_seconds: float,
        store: BucketStore | None = None,
        key_func: KeyFunc | None = None,
        message: str = "Rate limit exceeded",
        capacity: int | None = None,
    ) -> None:
        if rate <= 0:
            raise ValueError("rate must be > 0")
        if per_seconds <= 0:
            raise ValueError("per_seconds must be > 0")
        if capacity is not None and capacity <= 0:
            raise ValueError("capacity must be > 0")
        self.rate: int = rate
        self.per_seconds: float = per_seconds
        self.capacity: float = float(capacity if capacity is not None else rate)
        self.refill_rate: float = rate / per_seconds
        self.store: BucketStore = store if store is not None else InMemoryBucketStore()
        self.key_func: KeyFunc = key_func if key_func is not None else _default_key_func
        self.message: str = message
        self._clock: Clock = time.monotonic

    async def _resolve_key(self, request: Request) -> str:
        result = self.key_func(request)
        if inspect.isawaitable(result):
            return await result
        return result

    async def __call__(self, request: Request) -> None:
        key = await self._resolve_key(request)
        allowed, retry_after = await self.store.take(
            key, self.capacity, self.refill_rate, self._clock
        )
        if not allowed:
            seconds = max(1, math.ceil(retry_after))
            raise HTTPException(
                status_code=HTTP_429_TOO_MANY_REQUESTS,
                detail=self.message,
                headers={"Retry-After": str(seconds)},
            )
