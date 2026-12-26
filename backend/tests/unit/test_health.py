"""存活探针、就绪探针、X-Request-ID 透传与异常信封单元测试。"""

from __future__ import annotations

import httpx
import pytest

from app.core import database, redis
from app.core.errors import ErrorCode


async def test_health_liveness_returns_ok_envelope(
    async_client: httpx.AsyncClient,
) -> None:
    """存活探针应返回 HTTP 200、标准信封以及自动生成的 X-Request-ID。"""
    response = await async_client.get("/api/v1/health")

    assert response.status_code == 200
    request_id = response.headers.get("X-Request-ID")
    assert request_id is not None
    assert len(request_id) >= 16

    body = response.json()
    assert body["code"] == int(ErrorCode.OK)
    assert body["message"] == "ok"
    assert body["request_id"] == request_id
    assert body["data"]["status"] == "ok"
    assert body["data"]["version"] == "2.0.0"
    assert body["data"]["service"] == "SpikeAI"
    assert isinstance(body["data"]["timestamp"], str)


async def test_health_preserves_incoming_request_id(
    async_client: httpx.AsyncClient,
) -> None:
    """请求携带合法 X-Request-ID 时应原样透传至响应头与响应体。"""
    custom_id = "trace-spikeai-2026-0001"
    response = await async_client.get(
        "/api/v1/health",
        headers={"X-Request-ID": custom_id},
    )

    assert response.status_code == 200
    assert response.headers.get("X-Request-ID") == custom_id
    assert response.json()["request_id"] == custom_id


async def test_ready_returns_200_when_postgres_and_redis_healthy(
    async_client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PostgreSQL 与 Redis 均探活成功时应返回 HTTP 200 与 ready 状态。"""

    async def fake_ping_database() -> None:
        return None

    async def fake_ping_redis() -> bool:
        return True

    monkeypatch.setattr(database, "ping_database", fake_ping_database)
    monkeypatch.setattr(redis, "ping_redis", fake_ping_redis)

    response = await async_client.get("/api/v1/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == int(ErrorCode.OK)
    assert body["message"] == "ready"
    assert body["data"]["status"] == "ready"
    assert body["data"]["postgres"]["status"] == "ok"
    assert body["data"]["postgres"]["latency_ms"] >= 0.0
    assert body["data"]["redis"]["status"] == "ok"
    assert body["data"]["redis"]["latency_ms"] >= 0.0


async def test_ready_returns_503_when_postgres_fails(
    async_client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PostgreSQL 探活异常时应返回 HTTP 503 且精确标识 postgres 为 error。"""

    async def failing_ping_database() -> None:
        msg = "connection refused"
        raise ConnectionError(msg)

    async def fake_ping_redis() -> bool:
        return True

    monkeypatch.setattr(database, "ping_database", failing_ping_database)
    monkeypatch.setattr(redis, "ping_redis", fake_ping_redis)

    response = await async_client.get("/api/v1/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["code"] == int(ErrorCode.SERVICE_UNAVAILABLE)
    assert body["message"] == "service_not_ready"
    assert body["data"]["status"] == "degraded"
    assert body["data"]["postgres"]["status"] == "error"
    assert body["data"]["postgres"]["detail"] is not None
    assert body["data"]["redis"]["status"] == "ok"


async def test_ready_returns_503_when_redis_fails(
    async_client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Redis 探活失败或返回 False 时应返回 HTTP 503 且标识 redis 为 error。"""

    async def fake_ping_database() -> None:
        return None

    async def failing_ping_redis() -> bool:
        msg = "redis timeout"
        raise TimeoutError(msg)

    monkeypatch.setattr(database, "ping_database", fake_ping_database)
    monkeypatch.setattr(redis, "ping_redis", failing_ping_redis)

    response = await async_client.get("/api/v1/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["code"] == int(ErrorCode.SERVICE_UNAVAILABLE)
    assert body["data"]["status"] == "degraded"
    assert body["data"]["postgres"]["status"] == "ok"
    assert body["data"]["redis"]["status"] == "error"


async def test_not_found_returns_unified_api_response_envelope(
    async_client: httpx.AsyncClient,
) -> None:
    """未命中路由的 404 响应应统一包装为 ApiResponse JSON 并透传 X-Request-ID。"""
    response = await async_client.get(
        "/api/v1/non-existent-endpoint",
        headers={"X-Request-ID": "trace-404-check"},
    )

    assert response.status_code == 404
    assert response.headers.get("X-Request-ID") == "trace-404-check"
    body = response.json()
    assert body["code"] == int(ErrorCode.NOT_FOUND)
    assert body["request_id"] == "trace-404-check"
    assert body["data"] is None
