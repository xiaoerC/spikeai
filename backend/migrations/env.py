"""Alembic 异步单轨迁移入口。

固定读取 ``Settings.MIGRATION_DATABASE_URL`` 与 ``app.models.Base.metadata``,
开启字段类型与服务端默认值差异对比, 严禁运行期自动建表。

Usage:
    cd backend
    uv run alembic upgrade head
"""

from __future__ import annotations

import asyncio
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

# 确保从任意工作目录调用 alembic 均可解析 backend/src 下的 app 包
_SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from app.config import get_settings  # noqa: E402
from app.models import Base  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _resolve_migration_url() -> str:
    """获取数据库迁移专用连接串。"""
    return get_settings().MIGRATION_DATABASE_URL


def run_migrations_offline() -> None:
    """离线模式生成 SQL 迁移脚本, 不建立实际数据库连接。"""
    url = _resolve_migration_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """在同步桥接连接上配置并执行数据库迁移。"""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """基于异步引擎建立无连接池迁移会话并执行变更。"""
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _resolve_migration_url()

    connectable = async_engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    try:
        async with connectable.connect() as connection:
            await connection.run_sync(do_run_migrations)
    finally:
        await connectable.dispose()


def run_migrations_online() -> None:
    """在线模式通过 asyncio 驱动异步迁移流程。"""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
