"""SQLAlchemy 2.0 异步数据库基类与懒初始化连接池管理。

模块导入期不创建引擎与连接, 确保离线 OpenAPI 导出与单元测试无副作用;
所有表结构变更均由 Alembic 单轨迁移管理, 严禁运行期自动建表。

Usage:
    from fastapi import Depends
    from sqlalchemy.ext.asyncio import AsyncSession
    from app.core.database import get_async_db

    async def handler(db: AsyncSession = Depends(get_async_db)) -> None:
        ...
"""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from typing import Final

from sqlalchemy import MetaData, text
from sqlalchemy.ext.asyncio import (
    AsyncAttrs,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings

logger = logging.getLogger(__name__)

# 统一约束命名约定, 保障 Alembic 自动生成可预测、可回滚的约束与索引名称
NAMING_CONVENTION: Final[dict[str, str]] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(AsyncAttrs, DeclarativeBase):
    """全站 ORM 模型统一声明基类。"""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_async_engine() -> AsyncEngine:
    """懒初始化并返回全局异步数据库引擎。"""
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(
            settings.DATABASE_URL,
            pool_size=settings.DB_POOL_SIZE,
            max_overflow=settings.DB_MAX_OVERFLOW,
            pool_timeout=settings.DB_POOL_TIMEOUT,
            pool_pre_ping=True,
            echo=settings.DB_ECHO,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """懒初始化并返回全局异步会话工厂。"""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_async_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


async def get_async_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI 依赖注入: 提供请求级异步数据库会话, 异常时自动回滚。"""
    session_factory = get_session_factory()
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def ping_database() -> None:
    """执行轻量级 ``SELECT 1`` 探测 PostgreSQL 异步连接可用性。"""
    engine = get_async_engine()
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))


async def dispose_engine() -> None:
    """释放全局异步数据库引擎连接池并重置懒加载引用。"""
    global _engine, _session_factory
    if _engine is not None:
        logger.info("正在释放异步数据库连接池...")
        await _engine.dispose()
        _engine = None
    _session_factory = None


__all__ = [
    "NAMING_CONVENTION",
    "Base",
    "dispose_engine",
    "get_async_db",
    "get_async_engine",
    "get_session_factory",
    "ping_database",
]
