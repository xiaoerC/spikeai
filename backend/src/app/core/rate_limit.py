"""异步分布式限流器 (Redis 原子计数优先, 降级至带过期清理的内存桶) 与 FastAPI 依赖。

Usage:
    from fastapi import Depends
    from app.core.rate_limit import RateLimitDependency, check_rate_limit

    login_limit = Depends(RateLimitDependency("auth:login", max_requests=10, window_seconds=60))
    await check_rate_limit("auth:register", "203.0.113.10", max_requests=5, window_seconds=60)
"""

from __future__ import annotations

import logging
import time
from typing import Final

from fastapi import Request
from redis.exceptions import RedisError

from app.core.errors import RateLimitedException
from app.core.redis import get_redis_client

logger = logging.getLogger(__name__)

_DEFAULT_MAX_MEMORY_KEYS: Final[int] = 4096


def _extract_subject_ip(request: Request) -> str:
    """从 ``X-Forwarded-For`` 首段或直连客户端地址提取限流主体 IP。"""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first_hop = forwarded.split(",", 1)[0].strip()
        if first_hop:
            return first_hop
    if request.client is not None and request.client.host:
        return request.client.host
    return "unknown"


class RateLimiter:
    """基于固定时间窗口的异步限流器。

    优先调用 Redis ``INCR`` + ``EXPIRE`` 原子计数; 当 Redis 连接异常或超时时,
    记录告警并降级至带过期键清理的进程内内存计数桶。
    """

    def __init__(self, *, max_memory_keys: int = _DEFAULT_MAX_MEMORY_KEYS) -> None:
        self._max_memory_keys = max(1, max_memory_keys)
        self._memory_buckets: dict[str, tuple[int, float]] = {}

    def clear_memory_buckets(self) -> None:
        """清空进程内降级计数桶 (用于单元测试隔离)。"""
        self._memory_buckets.clear()

    def _prune_expired_memory_buckets(self, now: float) -> None:
        """清理已过期的内存计数桶, 防止降级状态下内存无限增长。"""
        expired_keys = [
            key for key, (_, expires_at) in self._memory_buckets.items() if expires_at <= now
        ]
        for key in expired_keys:
            self._memory_buckets.pop(key, None)

        if len(self._memory_buckets) > self._max_memory_keys:
            overflow = len(self._memory_buckets) - self._max_memory_keys
            oldest_keys = sorted(
                self._memory_buckets,
                key=lambda item_key: self._memory_buckets[item_key][1],
            )[:overflow]
            for key in oldest_keys:
                self._memory_buckets.pop(key, None)

    def _increment_memory_bucket(self, bucket_key: str, window_seconds: int) -> int:
        """在进程内内存计数桶中递增计数并维护过期时间。"""
        now = time.monotonic()
        self._prune_expired_memory_buckets(now)

        existing = self._memory_buckets.get(bucket_key)
        if existing is None or existing[1] <= now:
            count = 1
            expires_at = now + float(window_seconds)
        else:
            count = existing[0] + 1
            expires_at = existing[1]

        self._memory_buckets[bucket_key] = (count, expires_at)
        return count

    async def _increment_redis_bucket(self, bucket_key: str, window_seconds: int) -> int:
        """通过 Redis ``INCR`` + ``EXPIRE`` 递增固定窗口计数器。"""
        client = get_redis_client()
        current = int(await client.incr(bucket_key))
        if current == 1:
            await client.expire(bucket_key, window_seconds)
        return current

    async def check(
        self,
        scope: str,
        subject_key: str,
        *,
        max_requests: int,
        window_seconds: int,
    ) -> None:
        """检查主体在指定作用域与窗口内的请求配额, 超限时抛出 ``RateLimitedException``。"""
        if max_requests <= 0 or window_seconds <= 0:
            msg = "max_requests 与 window_seconds 必须为正整数"
            raise ValueError(msg)

        bucket_key = f"rate_limit:{scope}:{subject_key}"
        try:
            current_count = await self._increment_redis_bucket(bucket_key, window_seconds)
        except (RedisError, OSError, TimeoutError) as exc:
            logger.warning(
                "Redis 限流不可用, 降级至进程内内存桶: scope=%s err=%s",
                scope,
                exc,
            )
            current_count = self._increment_memory_bucket(bucket_key, window_seconds)

        if current_count > max_requests:
            raise RateLimitedException(
                "请求过于频繁, 请稍后重试",
                details={
                    "scope": scope,
                    "limit": max_requests,
                    "window_seconds": window_seconds,
                },
            )


_default_rate_limiter = RateLimiter()


def get_rate_limiter() -> RateLimiter:
    """返回全局默认异步限流器单例。"""
    return _default_rate_limiter


def clear_memory_buckets() -> None:
    """清空全局默认限流器的内存降级计数桶。"""
    _default_rate_limiter.clear_memory_buckets()


async def check_rate_limit(
    scope: str,
    subject_key: str,
    *,
    max_requests: int,
    window_seconds: int,
) -> None:
    """使用全局限流器校验请求频率, 超限时抛出 ``RateLimitedException``。"""
    await _default_rate_limiter.check(
        scope,
        subject_key,
        max_requests=max_requests,
        window_seconds=window_seconds,
    )


class RateLimitDependency:
    """FastAPI 路由级按客户端 IP 限流依赖。"""

    def __init__(self, scope: str, max_requests: int, window_seconds: int) -> None:
        if max_requests <= 0 or window_seconds <= 0:
            msg = "max_requests 与 window_seconds 必须为正整数"
            raise ValueError(msg)
        self.scope = scope
        self.max_requests = max_requests
        self.window_seconds = window_seconds

    async def __call__(self, request: Request) -> None:
        subject_ip = _extract_subject_ip(request)
        await check_rate_limit(
            self.scope,
            subject_ip,
            max_requests=self.max_requests,
            window_seconds=self.window_seconds,
        )


__all__ = [
    "RateLimitDependency",
    "RateLimiter",
    "check_rate_limit",
    "clear_memory_buckets",
    "get_rate_limiter",
]
