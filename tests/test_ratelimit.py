"""Tests for fastapi.ratelimit — token-bucket rate limiter."""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import patch

from fastapi import Depends, FastAPI, Request
from fastapi.ratelimit import BucketStore, InMemoryBucketStore, RateLimiter
from fastapi.testclient import TestClient

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_FAKE_TIME = 0.0


def _fake_monotonic() -> float:
    return _FAKE_TIME


def _set_time(t: float) -> None:
    global _FAKE_TIME
    _FAKE_TIME = t


def _make_app(
    limiter: RateLimiter,
    *,
    second_limiter: RateLimiter | None = None,
) -> FastAPI:
    app = FastAPI()

    @app.get("/resource", dependencies=[Depends(limiter)])
    async def resource() -> dict[str, str]:
        return {"status": "ok"}

    if second_limiter is not None:

        @app.get("/other", dependencies=[Depends(second_limiter)])
        async def other() -> dict[str, str]:
            return {"status": "ok"}

    return app


# ---------------------------------------------------------------------------
# 1. Requests under the limit are allowed.
# ---------------------------------------------------------------------------


def test_requests_under_limit_allowed() -> None:
    _set_time(100.0)
    store = InMemoryBucketStore()
    limiter = RateLimiter(rate=5, per_seconds=1, store=store)
    app = _make_app(limiter)
    client = TestClient(app)

    with patch("fastapi.ratelimit.time.monotonic", _fake_monotonic):
        for _ in range(5):
            resp = client.get("/resource")
            assert resp.status_code == 200
            assert resp.json() == {"status": "ok"}


# ---------------------------------------------------------------------------
# 2. Requests over the limit receive 429.
# ---------------------------------------------------------------------------


def test_requests_over_limit_get_429() -> None:
    _set_time(200.0)
    store = InMemoryBucketStore()
    limiter = RateLimiter(rate=3, per_seconds=1, store=store)
    app = _make_app(limiter)
    client = TestClient(app)

    with patch("fastapi.ratelimit.time.monotonic", _fake_monotonic):
        for _ in range(3):
            resp = client.get("/resource")
            assert resp.status_code == 200

        resp = client.get("/resource")
        assert resp.status_code == 429


# ---------------------------------------------------------------------------
# 3. Retry-After header is present and numerically reasonable.
# ---------------------------------------------------------------------------


def test_retry_after_header_present_and_reasonable() -> None:
    _set_time(300.0)
    store = InMemoryBucketStore()
    limiter = RateLimiter(rate=2, per_seconds=10, store=store)
    app = _make_app(limiter)
    client = TestClient(app)

    with patch("fastapi.ratelimit.time.monotonic", _fake_monotonic):
        client.get("/resource")
        client.get("/resource")
        resp = client.get("/resource")
        assert resp.status_code == 429
        retry_after = int(resp.headers["Retry-After"])
        assert 1 <= retry_after <= 10


# ---------------------------------------------------------------------------
# 4. Bucket refills correctly after the configured interval.
# ---------------------------------------------------------------------------


def test_bucket_refills_over_time() -> None:
    _set_time(400.0)
    store = InMemoryBucketStore()
    limiter = RateLimiter(rate=2, per_seconds=1, store=store)
    app = _make_app(limiter)
    client = TestClient(app)

    with patch("fastapi.ratelimit.time.monotonic", _fake_monotonic):
        client.get("/resource")
        client.get("/resource")
        resp = client.get("/resource")
        assert resp.status_code == 429

        _set_time(401.0)  # 1 second later — full refill
        resp = client.get("/resource")
        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# 5. Two different keys have independent buckets.
# ---------------------------------------------------------------------------


def test_different_keys_independent() -> None:
    _set_time(500.0)
    store = InMemoryBucketStore()

    def key_from_header(request: Request) -> str:
        return request.headers.get("x-user", "default")

    limiter = RateLimiter(rate=1, per_seconds=1, store=store, key_func=key_from_header)
    app = _make_app(limiter)
    client = TestClient(app)

    with patch("fastapi.ratelimit.time.monotonic", _fake_monotonic):
        resp = client.get("/resource", headers={"x-user": "alice"})
        assert resp.status_code == 200

        resp = client.get("/resource", headers={"x-user": "alice"})
        assert resp.status_code == 429

        resp = client.get("/resource", headers={"x-user": "bob"})
        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# 6. A custom sync key_func is invoked and used.
# ---------------------------------------------------------------------------


def test_custom_sync_key_func() -> None:
    _set_time(600.0)
    store = InMemoryBucketStore()
    calls: list[str] = []

    def my_key(request: Request) -> str:
        key = request.headers.get("x-tenant", "default")
        calls.append(key)
        return key

    limiter = RateLimiter(rate=1, per_seconds=1, store=store, key_func=my_key)
    app = _make_app(limiter)
    client = TestClient(app)

    with patch("fastapi.ratelimit.time.monotonic", _fake_monotonic):
        client.get("/resource", headers={"x-tenant": "acme"})
        assert calls == ["acme"]


# ---------------------------------------------------------------------------
# 7. A custom async key_func is awaited and used.
# ---------------------------------------------------------------------------


def test_custom_async_key_func() -> None:
    _set_time(700.0)
    store = InMemoryBucketStore()
    calls: list[str] = []

    async def my_async_key(request: Request) -> str:
        key = request.headers.get("x-tenant", "default")
        calls.append(key)
        return key

    limiter = RateLimiter(rate=1, per_seconds=1, store=store, key_func=my_async_key)
    app = _make_app(limiter)
    client = TestClient(app)

    with patch("fastapi.ratelimit.time.monotonic", _fake_monotonic):
        client.get("/resource", headers={"x-tenant": "globex"})
        assert calls == ["globex"]


# ---------------------------------------------------------------------------
# 8. Concurrent requests: only `rate` succeed per window.
# ---------------------------------------------------------------------------


def test_concurrent_requests_respect_limit() -> None:
    _set_time(800.0)
    store = InMemoryBucketStore()
    limiter = RateLimiter(rate=5, per_seconds=60, store=store)
    app = _make_app(limiter)

    with patch("fastapi.ratelimit.time.monotonic", _fake_monotonic):

        async def _fire() -> list[int]:
            import httpx

            transport = httpx.ASGITransport(app=app)  # type: ignore[arg-type]
            async with httpx.AsyncClient(
                transport=transport, base_url="http://testserver"
            ) as ac:
                tasks = [ac.get("/resource") for _ in range(10)]
                results = await asyncio.gather(*tasks)
                return [r.status_code for r in results]

        statuses = asyncio.run(_fire())
        allowed = statuses.count(200)
        denied = statuses.count(429)
        assert allowed == 5
        assert denied == 5


# ---------------------------------------------------------------------------
# 9. A custom BucketStore is honored (MockStore).
# ---------------------------------------------------------------------------


class MockStore(BucketStore):
    def __init__(self, allow: bool = True, retry_after: float = 0.0) -> None:
        self.allow = allow
        self.retry_after = retry_after
        self.calls: list[dict[str, Any]] = []

    async def acquire(
        self,
        key: str,
        rate: float,
        per_seconds: float,
        monotonic_now: float,
    ) -> tuple[bool, float]:
        self.calls.append(
            {
                "key": key,
                "rate": rate,
                "per_seconds": per_seconds,
                "monotonic_now": monotonic_now,
            }
        )
        return self.allow, self.retry_after


def test_custom_bucket_store_honored() -> None:
    mock = MockStore(allow=False, retry_after=42.0)
    limiter = RateLimiter(rate=99, per_seconds=60, store=mock)
    app = _make_app(limiter)
    client = TestClient(app)

    resp = client.get("/resource")
    assert resp.status_code == 429
    assert resp.headers["Retry-After"] == "42"
    assert len(mock.calls) == 1
    assert mock.calls[0]["rate"] == 99
    assert mock.calls[0]["per_seconds"] == 60


def test_custom_bucket_store_allows() -> None:
    mock = MockStore(allow=True)
    limiter = RateLimiter(rate=1, per_seconds=1, store=mock)
    app = _make_app(limiter)
    client = TestClient(app)

    resp = client.get("/resource")
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# 10. The 429 response body is JSON containing a `detail` field.
# ---------------------------------------------------------------------------


def test_429_body_has_detail() -> None:
    _set_time(1000.0)
    store = InMemoryBucketStore()
    limiter = RateLimiter(rate=1, per_seconds=1, store=store)
    app = _make_app(limiter)
    client = TestClient(app)

    with patch("fastapi.ratelimit.time.monotonic", _fake_monotonic):
        client.get("/resource")
        resp = client.get("/resource")
        assert resp.status_code == 429
        body = resp.json()
        assert "detail" in body
        assert isinstance(body["detail"], str)


# ---------------------------------------------------------------------------
# 11. Two endpoints with different limits remain independent.
# ---------------------------------------------------------------------------


def test_two_endpoints_independent() -> None:
    _set_time(1100.0)
    store = InMemoryBucketStore()
    limiter_a = RateLimiter(rate=1, per_seconds=1, store=store)
    limiter_b = RateLimiter(rate=3, per_seconds=1, store=store)

    app = FastAPI()

    @app.get("/a", dependencies=[Depends(limiter_a)])
    async def ep_a() -> dict[str, str]:
        return {"ep": "a"}

    @app.get("/b", dependencies=[Depends(limiter_b)])
    async def ep_b() -> dict[str, str]:
        return {"ep": "b"}

    client = TestClient(app)

    with patch("fastapi.ratelimit.time.monotonic", _fake_monotonic):
        resp = client.get("/a")
        assert resp.status_code == 200
        resp = client.get("/a")
        assert resp.status_code == 429

        for _ in range(3):
            resp = client.get("/b")
            assert resp.status_code == 200
        resp = client.get("/b")
        assert resp.status_code == 429


# ---------------------------------------------------------------------------
# 12. When request.client is None, behavior is deterministic.
# ---------------------------------------------------------------------------


def test_request_client_none_uses_sentinel() -> None:
    _set_time(1200.0)
    store = InMemoryBucketStore()
    limiter = RateLimiter(rate=1, per_seconds=1, store=store)
    app = _make_app(limiter)

    with patch("fastapi.ratelimit.time.monotonic", _fake_monotonic):
        from starlette.testclient import TestClient as _TC

        client = _TC(app)

        with patch.object(Request, "client", new_callable=lambda: property(lambda self: None)):
            resp = client.get("/resource")
            assert resp.status_code == 200

            resp = client.get("/resource")
            assert resp.status_code == 429
