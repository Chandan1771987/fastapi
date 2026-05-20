# Rate Limiting { #rate-limiting }

**FastAPI** ships with a small, dependency-injectable **token-bucket** rate limiter you can attach to any path operation with `Depends()`. There are no extra runtime dependencies — it uses only the standard library.

## A quick example { #a-quick-example }

```Python
from fastapi import FastAPI, Depends
from fastapi.ratelimit import RateLimiter, InMemoryBucketStore

app = FastAPI()
limiter = RateLimiter(rate=10, per_seconds=1, store=InMemoryBucketStore())


@app.get("/items", dependencies=[Depends(limiter)])
async def list_items():
    return []
```

That configures the endpoint to allow up to **10 requests per second per client IP**. Excess requests get an HTTP **429 Too Many Requests** response:

```json
{"detail": "Rate limit exceeded"}
```

…with a `Retry-After` header (in whole seconds) telling the client when it can try again.

## How the token bucket works { #how-the-token-bucket-works }

Each unique key (by default, each client IP) has its own bucket of tokens. Every request consumes one token. Tokens refill **continuously** at a rate of `rate / per_seconds` per second, up to the bucket's `capacity` (which defaults to `rate`, so the burst size matches the steady-state rate).

This means:

* Short bursts are allowed up to `capacity` requests.
* Sustained throughput is capped at `rate` requests every `per_seconds` seconds.
* The bucket refills using `time.monotonic()`, so it is not affected by wall-clock jumps (NTP, DST).

## Keying by user, API key, or tenant { #keying-by-user-api-key-or-tenant }

By default the limiter keys each bucket by `request.client.host`. You can supply any `key_func` — sync or async — to key by user, API key, tenant, header, etc.

```Python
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

/// tip

When `request.client` is `None` (some proxy configurations, or test clients without a transport), the default `key_func` returns a sentinel key shared across all clientless requests. In production behind a proxy, supply a `key_func` that reads the real client from a trusted header.

///

## Independent endpoints { #independent-endpoints }

Each `RateLimiter` instance has its own bucket store and budget. Two endpoints with two different limiters are isolated — exhausting one does not affect the other.

```Python
from fastapi import FastAPI, Depends
from fastapi.ratelimit import RateLimiter, InMemoryBucketStore

app = FastAPI()

write_limiter = RateLimiter(rate=2, per_seconds=1, store=InMemoryBucketStore())
read_limiter = RateLimiter(rate=100, per_seconds=1, store=InMemoryBucketStore())


@app.post("/items", dependencies=[Depends(write_limiter)])
async def create_item():
    return {"created": True}


@app.get("/items", dependencies=[Depends(read_limiter)])
async def list_items():
    return []
```

## Plugging in a different storage backend { #plugging-in-a-different-storage-backend }

The `BucketStore` interface is a single async method:

```Python
class BucketStore:
    async def take(
        self,
        key: str,
        capacity: float,
        refill_rate: float,
        clock,
    ) -> tuple[bool, float]:
        ...
```

`take` is responsible for atomically reading the bucket state, refilling it based on elapsed time, and either taking one token or rejecting the request. The returned tuple is `(allowed, retry_after_seconds)`.

This interface is enough to implement a shared backend (Redis, Memcached, a SQL table, etc.) without changing FastAPI itself. Only the in-process `InMemoryBucketStore` ships with the library; distributed backends are out of scope for the standard library.

## Response details { #response-details }

When a request is rejected the limiter raises an `HTTPException`:

* **Status:** `429 Too Many Requests`
* **Body:** `{"detail": "<message>"}` — customize via the `message=` argument.
* **Headers:** `Retry-After: <seconds>` — always an integer, rounded **up** so clients do not retry too soon.

## Parameters { #parameters }

| Name | Type | Default | Description |
|---|---|---|---|
| `rate` | `int` | required | Requests allowed per `per_seconds`. |
| `per_seconds` | `float` | required | Window length in seconds. |
| `store` | `BucketStore` | `InMemoryBucketStore()` | Storage backend. |
| `key_func` | `Callable[[Request], str \| Awaitable[str]]` | client IP | Bucket key resolver. |
| `message` | `str` | `"Rate limit exceeded"` | Detail string for the 429 body. |
| `capacity` | `int` | `rate` | Maximum burst size. |
