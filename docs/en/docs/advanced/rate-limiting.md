# Rate Limiting

You can add **token-bucket rate limiting** to any FastAPI endpoint using the
built-in `RateLimiter` dependency.

## Quick start

```python
from fastapi import Depends, FastAPI
from fastapi.ratelimit import InMemoryBucketStore, RateLimiter

app = FastAPI()
limiter = RateLimiter(rate=10, per_seconds=1, store=InMemoryBucketStore())


@app.get("/items", dependencies=[Depends(limiter)])
async def list_items():
    return [{"item": "Portal Gun"}]
```

Requests within the configured rate succeed normally.  Requests that exceed the
rate receive an **HTTP 429** response with a JSON body `{"detail": "Rate limit exceeded"}`
and a `Retry-After` header indicating how many seconds to wait.

## How it works

The limiter uses the **token-bucket** algorithm:

* A bucket starts with `rate` tokens.
* Each request consumes one token.
* Tokens are continuously refilled at `rate / per_seconds` tokens per second,
  up to a maximum of `rate`.

## Per-key isolation

By default every client IP address gets its own bucket.  You can override this
with a custom `key_func`:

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

The `key_func` can be a regular function **or** an `async` function — both are
supported.

/// note

When `request.client` is `None` (e.g. behind certain proxies or in tests
without a transport), the default key function uses the sentinel key
`"__no_client__"`.  All such requests share a single bucket.  Supply a custom
`key_func` if this is not the behavior you want.

///

## Per-endpoint isolation

Each `RateLimiter` instance maintains its own key namespace scoped to the
store.  Two endpoints using *different* limiter instances are independent even
if they share the same store, because the default key function incorporates the
client identity and each endpoint gets a separate `Depends()` call.

## Pluggable storage

The `InMemoryBucketStore` works well for single-process deployments.  For
multi-process or distributed setups, implement the `BucketStore` interface:

```python
from fastapi.ratelimit import BucketStore


class RedisBucketStore(BucketStore):
    async def acquire(
        self,
        key: str,
        rate: float,
        per_seconds: float,
        monotonic_now: float,
    ) -> tuple[bool, float]:
        # Your Redis-backed logic here …
        ...
```

The `acquire` method must return a `(allowed, retry_after)` tuple where
`retry_after` is `0.0` when `allowed` is `True`, or the seconds until a token
is available when `False`.

## API reference

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `rate` | `float` | `10` | Maximum tokens (requests) in the bucket. |
| `per_seconds` | `float` | `1` | Time window in seconds over which `rate` tokens are replenished. |
| `store` | `BucketStore` | *(required)* | Storage backend for bucket state. |
| `key_func` | `Callable` | client IP | Function `(Request) -> str` that returns the bucket key. |
