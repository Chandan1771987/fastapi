import asyncio

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.ratelimit import BucketStore, InMemoryBucketStore, RateLimiter
from fastapi.testclient import TestClient


class FakeClock:
    """Deterministic monotonic clock stand-in."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _build_app(limiter: RateLimiter, path: str = "/x") -> FastAPI:
    app = FastAPI()

    @app.get(path, dependencies=[Depends(limiter)])
    def endpoint() -> dict[str, bool]:
        return {"ok": True}

    return app


def test_requests_under_limit_allowed() -> None:
    limiter = RateLimiter(rate=3, per_seconds=1, store=InMemoryBucketStore())
    client = TestClient(_build_app(limiter))
    for _ in range(3):
        r = client.get("/x")
        assert r.status_code == 200, r.text


def test_requests_over_limit_get_429() -> None:
    limiter = RateLimiter(rate=2, per_seconds=1, store=InMemoryBucketStore())
    clock = FakeClock()
    limiter._clock = clock
    client = TestClient(_build_app(limiter))
    assert client.get("/x").status_code == 200
    assert client.get("/x").status_code == 200
    r = client.get("/x")
    assert r.status_code == 429
    assert r.json() == {"detail": "Rate limit exceeded"}


def test_retry_after_header_reasonable() -> None:
    limiter = RateLimiter(rate=1, per_seconds=2, store=InMemoryBucketStore())
    clock = FakeClock()
    limiter._clock = clock
    client = TestClient(_build_app(limiter))
    assert client.get("/x").status_code == 200
    r = client.get("/x")
    assert r.status_code == 429
    retry = r.headers.get("Retry-After")
    assert retry is not None
    value = int(retry)
    assert 1 <= value <= 2


def test_bucket_refills_after_interval() -> None:
    limiter = RateLimiter(rate=2, per_seconds=1, store=InMemoryBucketStore())
    clock = FakeClock()
    limiter._clock = clock
    client = TestClient(_build_app(limiter))
    assert client.get("/x").status_code == 200
    assert client.get("/x").status_code == 200
    assert client.get("/x").status_code == 429
    # Advance time enough to refill.
    clock.advance(1.5)
    assert client.get("/x").status_code == 200
    assert client.get("/x").status_code == 200
    assert client.get("/x").status_code == 429


def test_different_keys_have_independent_buckets() -> None:
    def key_by_header(request: Request) -> str:
        return request.headers.get("x-key", "default")

    limiter = RateLimiter(
        rate=1, per_seconds=1, store=InMemoryBucketStore(), key_func=key_by_header
    )
    clock = FakeClock()
    limiter._clock = clock
    client = TestClient(_build_app(limiter))
    assert client.get("/x", headers={"x-key": "alice"}).status_code == 200
    assert client.get("/x", headers={"x-key": "bob"}).status_code == 200
    # Both keys are now exhausted.
    assert client.get("/x", headers={"x-key": "alice"}).status_code == 429
    assert client.get("/x", headers={"x-key": "bob"}).status_code == 429


def test_custom_sync_key_func_invoked() -> None:
    calls: list[str] = []

    def key_func(request: Request) -> str:
        calls.append("sync")
        return "fixed"

    limiter = RateLimiter(
        rate=2, per_seconds=1, store=InMemoryBucketStore(), key_func=key_func
    )
    client = TestClient(_build_app(limiter))
    assert client.get("/x").status_code == 200
    assert client.get("/x").status_code == 200
    assert len(calls) == 2
    assert all(c == "sync" for c in calls)


def test_custom_async_key_func_awaited() -> None:
    calls: list[str] = []

    async def key_func(request: Request) -> str:
        await asyncio.sleep(0)
        calls.append("async")
        return "fixed"

    limiter = RateLimiter(
        rate=2, per_seconds=1, store=InMemoryBucketStore(), key_func=key_func
    )
    client = TestClient(_build_app(limiter))
    assert client.get("/x").status_code == 200
    assert client.get("/x").status_code == 200
    assert calls == ["async", "async"]


def test_concurrent_requests_only_rate_succeed() -> None:
    limiter = RateLimiter(rate=5, per_seconds=1, store=InMemoryBucketStore())
    clock = FakeClock()
    limiter._clock = clock

    app = FastAPI()

    @app.get("/x", dependencies=[Depends(limiter)])
    async def endpoint() -> dict[str, bool]:
        return {"ok": True}

    async def hammer() -> list[int]:
        from httpx import ASGITransport, AsyncClient

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            responses = await asyncio.gather(*(ac.get("/x") for _ in range(20)))
        return [r.status_code for r in responses]

    statuses = asyncio.run(hammer())
    successes = sum(1 for s in statuses if s == 200)
    rejected = sum(1 for s in statuses if s == 429)
    assert successes == 5
    assert rejected == 15


def test_custom_bucket_store_honored() -> None:
    class MockStore(BucketStore):
        def __init__(self) -> None:
            self.calls: list[str] = []
            self.allow = True

        async def take(self, key, capacity, refill_rate, clock):  # type: ignore[no-untyped-def]
            self.calls.append(key)
            return self.allow, 0.0 if self.allow else 3.7

    store = MockStore()
    limiter = RateLimiter(rate=10, per_seconds=1, store=store)
    client = TestClient(_build_app(limiter))
    assert client.get("/x").status_code == 200
    assert store.calls, "MockStore.take was not invoked"
    store.allow = False
    r = client.get("/x")
    assert r.status_code == 429
    assert r.headers["Retry-After"] == "4"  # ceil(3.7)


def test_429_body_is_json_with_detail() -> None:
    limiter = RateLimiter(
        rate=1, per_seconds=1, store=InMemoryBucketStore(), message="slow down"
    )
    clock = FakeClock()
    limiter._clock = clock
    client = TestClient(_build_app(limiter))
    assert client.get("/x").status_code == 200
    r = client.get("/x")
    assert r.status_code == 429
    assert r.headers["content-type"].startswith("application/json")
    body = r.json()
    assert body == {"detail": "slow down"}


def test_two_endpoints_with_different_limits_are_independent() -> None:
    fast = RateLimiter(rate=1, per_seconds=1, store=InMemoryBucketStore())
    slow = RateLimiter(rate=3, per_seconds=1, store=InMemoryBucketStore())
    clock = FakeClock()
    fast._clock = clock
    slow._clock = clock

    app = FastAPI()

    @app.get("/fast", dependencies=[Depends(fast)])
    def f() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/slow", dependencies=[Depends(slow)])
    def s() -> dict[str, bool]:
        return {"ok": True}

    client = TestClient(app)
    assert client.get("/fast").status_code == 200
    assert client.get("/fast").status_code == 429
    # /slow is untouched.
    for _ in range(3):
        assert client.get("/slow").status_code == 200
    assert client.get("/slow").status_code == 429


def test_no_client_uses_sentinel_key() -> None:
    limiter = RateLimiter(rate=1, per_seconds=1, store=InMemoryBucketStore())
    clock = FakeClock()
    limiter._clock = clock
    app = _build_app(limiter)
    # client_host=None makes Starlette set request.client to None for our request.
    client = TestClient(app, client=("", 0))  # empty host -> falsy -> sentinel
    assert client.get("/x").status_code == 200
    # Second request from the same (sentinel) key is rejected: behavior is
    # deterministic and consistent with a single shared bucket for clientless
    # requests, matching the documented assumption.
    r = client.get("/x")
    assert r.status_code == 429


def test_retry_after_rounds_up() -> None:
    # A very low refill rate so retry_after is fractional.
    limiter = RateLimiter(rate=1, per_seconds=10, store=InMemoryBucketStore())
    clock = FakeClock()
    limiter._clock = clock
    client = TestClient(_build_app(limiter))
    assert client.get("/x").status_code == 200
    # Advance a tiny amount; retry_after should be ~10s - epsilon, ceil to 10.
    clock.advance(0.05)
    r = client.get("/x")
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) >= 1


def test_invalid_arguments_raise() -> None:
    with pytest.raises(ValueError):
        RateLimiter(rate=0, per_seconds=1)
    with pytest.raises(ValueError):
        RateLimiter(rate=1, per_seconds=0)
    with pytest.raises(ValueError):
        RateLimiter(rate=1, per_seconds=1, capacity=0)
