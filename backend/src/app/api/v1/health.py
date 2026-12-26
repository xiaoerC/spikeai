"""进程存活与核心基础设施就绪探针路由。

- ``GET /api/v1/health``: 无阻塞进程存活探针, 不依赖外部数据库或缓存。
- ``GET /api/v1/ready``: 并发探活 PostgreSQL (``SELECT 1``) 与 Redis (``PING``),
  任一核心依赖不可用时返回 HTTP 503 与结构化状态载荷。

Usage:
    # 挂载至 /api/v1 后可直接请求:
    # GET /api/v1/health
    # GET /api/v1/ready
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response, status

from app.config import get_settings
from app.core import database, redis
from app.core.errors import ErrorCode
from app.core.response import ApiResponse, fail, ok
from app.schemas.health import HealthData, ReadyData, ReadyDependency

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


def _get_request_id(request: Request) -> str | None:
    """从请求上下文中提取链路追踪 ID。"""
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


async def _probe_postgres(*, include_detail: bool) -> ReadyDependency:
    """并发探活 PostgreSQL (执行 ``SELECT 1``)。"""
    started = time.perf_counter()
    try:
        await database.ping_database()
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return ReadyDependency(status="ok", latency_ms=latency_ms, detail=None)
    except Exception as exc:
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        logger.warning("PostgreSQL 就绪探活失败: %s", exc)
        detail = f"{type(exc).__name__}: {exc}" if include_detail else "postgres_unavailable"
        return ReadyDependency(status="error", latency_ms=latency_ms, detail=detail)


async def _probe_redis(*, include_detail: bool) -> ReadyDependency:
    """并发探活 Redis (执行 ``PING``)。"""
    started = time.perf_counter()
    try:
        pong = await redis.ping_redis()
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        if not pong:
            logger.warning("Redis 就绪探活返回非预期响应: %r", pong)
            return ReadyDependency(
                status="error",
                latency_ms=latency_ms,
                detail="redis_ping_failed",
            )
        return ReadyDependency(status="ok", latency_ms=latency_ms, detail=None)
    except Exception as exc:
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        logger.warning("Redis 就绪探活失败: %s", exc)
        detail = f"{type(exc).__name__}: {exc}" if include_detail else "redis_unavailable"
        return ReadyDependency(status="error", latency_ms=latency_ms, detail=detail)


@router.get(
    "/health",
    response_model=ApiResponse[HealthData],
    summary="进程存活探针",
)
async def liveness_probe(request: Request) -> ApiResponse[HealthData]:
    """返回服务进程存活状态, 不阻断、不触碰外部连接。"""
    settings = get_settings()
    payload = HealthData(
        status="ok",
        service=settings.APP_NAME,
        version=settings.APP_VERSION,
        env=settings.APP_ENV,
        timestamp=datetime.now(UTC),
    )
    return ok(data=payload, message="ok", request_id=_get_request_id(request))


@router.get(
    "/ready",
    response_model=ApiResponse[ReadyData],
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ApiResponse[ReadyData],
            "description": "任一核心依赖不可用",
        }
    },
    summary="核心依赖就绪探针",
)
async def readiness_probe(
    request: Request,
    response: Response,
) -> ApiResponse[ReadyData]:
    """并发校验 PostgreSQL 与 Redis 实时连通性, 任一不健康则返回 HTTP 503。"""
    settings = get_settings()
    include_detail = settings.DEBUG and settings.APP_ENV != "production"

    pg_status, redis_status = await asyncio.gather(
        _probe_postgres(include_detail=include_detail),
        _probe_redis(include_detail=include_detail),
    )
    all_ready = pg_status.status == "ok" and redis_status.status == "ok"

    ready_data = ReadyData(
        status="ready" if all_ready else "degraded",
        service=settings.APP_NAME,
        version=settings.APP_VERSION,
        timestamp=datetime.now(UTC),
        postgres=pg_status,
        redis=redis_status,
    )
    request_id = _get_request_id(request)

    if not all_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return fail(
            ErrorCode.SERVICE_UNAVAILABLE,
            "service_not_ready",
            data=ready_data,
            request_id=request_id,
        )

    return ok(data=ready_data, message="ready", request_id=request_id)


__all__ = ["router"]
