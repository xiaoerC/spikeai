"""异步 Redis 客户端懒初始化与生命周期管理。

模块导入期不发起网络连接, 确保离线 OpenAPI 导出与单元测试无外部依赖副作用。

Usage:
    from app.core.redis import ping_redis

    healthy = await ping_redis()
"""

from __future__ import annotations

import logging

import redis.asyncio as aioredis

from app.config import get_settings

logger = logging.getLogger(__name__)

_redis_client: aioredis.Redis | None = None


def get_redis_client() -> aioredis.Redis:
    """懒初始化并返回全局异步 Redis 客户端单例。"""
    global _redis_client
    if _redis_client is None:
        settings = get_settings()
        _redis_client = aioredis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=3,
            socket_timeout=3,
        )
    return _redis_client


async def ping_redis() -> bool:
    """向 Redis 发送 ``PING`` 探活并返回响应布尔结果。"""
    client = get_redis_client()
    result = await client.ping()
    return bool(result)


async def close_redis_client() -> None:
    """优雅关闭异步 Redis 客户端连接池并重置懒加载引用。"""
    global _redis_client
    if _redis_client is not None:
        logger.info("正在关闭异步 Redis 连接池...")
        await _redis_client.aclose()
        _redis_client = None


__all__ = ["close_redis_client", "get_redis_client", "ping_redis"]
