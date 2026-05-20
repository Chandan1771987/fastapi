"""Token-bucket rate limiter for FastAPI.

Provides a dependency-injectable rate limiter that can be attached to any
route via ``Depends()``.

## Example — basic per-IP limiting

```python
from fastapi import Depends, FastAPI
from fastapi.ratelimit import InMemoryBucketStore, RateLimiter

app = FastAPI()
limiter = RateLimiter(rate=10, per_seconds=1, store=InMemoryBucketStore())


@app.get("/items", dependencies=[Depends(limiter)])
async def list_items():
    return [{"item": "Portal Gun"}]
```

## Example — custom key function

```python
from fastapi import Depends, FastAPI, Request
from fastapi.ratelimit import InMemoryBucketStore, RateLimiter


def key_by_api_key(request: Request) -> str:
    return request.headers.get("x-api-key", "anonymous")


app = FastAPI()
limiter = RateLimiter(
    rate=5,
    per_seconds=60,
    store=InMemoryBucketStore(),
    key_func=key_by_api_key,
)


@app.get("/search", dependencies=[Depends(limiter)])
async def search():
    return {"results": []}
```
"""

from __future__ import annotations

import asyncio
import inspect
import math
import time
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable

from fastapi.exceptions import HTTPException
from starlette.requests import Request

KeyFunc = Callable[[Request], str] | Callable[[Request], Awaitable[str]]


def _default_key_func(request: Request) -> str:
    if request.client is not None:
        return request.client.host
    return "__no_client__"


class BucketStore(ABC):
    """Abstract interface for token-bucket storage backends."""

    @abstractmethod
    async def acquire(
        self,
        key: str,
        rate: float,
        per_seconds: float,
        monotonic_now: float,
    ) -> tuple[bool, float]:
        """Try to consume one token for *key*.

        Returns ``(allowed, retry_after)`` where *retry_after* is ``0.0``
        when *allowed* is ``True``, or the number of seconds until a token
        becomes available when ``False``.
        """
        ...  # pragma: no cover


class InMemoryBucketStore(BucketStore):
    """In-process token-bucket store backed by a ``dict``.

    Each key maps to ``(tokens, last_refill_time)``.  A single
    ``asyncio.Lock`` serialises all read-modify-write operations.
    """

    def __init__(self) -> None:
        self._buckets: dict[str, tuple[float, float]] = {}
        self._lock = asyncio.Lock()

    async def acquire(
        self,
        key: str,
        rate: float,
        per_seconds: float,
        monotonic_now: float,
    ) -> tuple[bool, float]:
        async with self._lock:
            if key in self._buckets:
                tokens, last_refill = self._buckets[key]
            else:
                tokens = rate
                last_refill = monotonic_now

            elapsed = monotonic_now - last_refill
            refill_rate = rate / per_seconds
            tokens = min(rate, tokens + elapsed * refill_rate)
            last_refill = monotonic_now

            if tokens >= 1.0:
                tokens -= 1.0
                self._buckets[key] = (tokens, last_refill)
                return True, 0.0

            deficit = 1.0 - tokens
            retry_after = deficit / refill_rate
            self._buckets[key] = (tokens, last_refill)
            return False, retry_after


class RateLimiter:
    """A dependency-injectable token-bucket rate limiter.

    Instantiate once with the desired *rate* (tokens per *per_seconds*
    window) and a *store*, then pass the instance to ``Depends()``.

    When the limit is exceeded the limiter raises an
    ``HTTPException(429)`` with a ``Retry-After`` header.
    """

    def __init__(
        self,
        *,
        rate: float = 10,
        per_seconds: float = 1,
        store: BucketStore,
        key_func: KeyFunc | None = None,
    ) -> None:
        self.rate = rate
        self.per_seconds = per_seconds
        self.store = store
        self.key_func: KeyFunc = key_func or _default_key_func

    async def __call__(self, request: Request) -> None:
        if inspect.iscoroutinefunction(self.key_func):
            raw_key: str = await self.key_func(request)
        else:
            raw_key = self.key_func(request)  # type: ignore[assignment]

        key = f"{id(self)}:{raw_key}"
        now = time.monotonic()
        allowed, retry_after = await self.store.acquire(
            key=key,
            rate=self.rate,
            per_seconds=self.per_seconds,
            monotonic_now=now,
        )

        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded",
                headers={"Retry-After": str(math.ceil(retry_after))},
            )


__all__ = ["BucketStore", "InMemoryBucketStore", "RateLimiter"]
