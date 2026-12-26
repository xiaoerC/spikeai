"""SpikeAI v2 幂等种子数据初始化入口。

当前底座阶段执行 PostgreSQL 与 Redis 异步连通性自检并输出结构化初始化就绪摘要;
随着业务表通过 Alembic 迁移落地, 各类幂等种子任务可增量注册至 ``run_seed_init``。

Usage:
    cd backend
    uv run python scripts/seed_init.py
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from app.config import get_settings  # noqa: E402
from app.core.database import dispose_engine, ping_database  # noqa: E402
from app.core.redis import close_redis_client, ping_redis  # noqa: E402

logger = logging.getLogger("spikeai.seed_init")


@dataclass(slots=True)
class DependencyCheckResult:
    """单个基础设施依赖的连通性自检结果。"""

    ok: bool
    detail: str


@dataclass(slots=True)
class SeedInitSummary:
    """幂等种子初始化执行摘要。"""

    service: str
    version: str
    env: str
    executed_at: str
    postgres: DependencyCheckResult
    redis: DependencyCheckResult
    seed_tasks_executed: list[str]
    ready: bool


async def _check_postgres() -> DependencyCheckResult:
    """探测 PostgreSQL 异步连接可用性。"""
    try:
        await ping_database()
        return DependencyCheckResult(ok=True, detail="SELECT 1 succeeded")
    except Exception as exc:
        logger.error("PostgreSQL 连通性自检失败: %s", exc)
        return DependencyCheckResult(ok=False, detail=f"{type(exc).__name__}: {exc}")


async def _check_redis() -> DependencyCheckResult:
    """探测 Redis 异步连接可用性。"""
    try:
        pong = await ping_redis()
        if not pong:
            return DependencyCheckResult(ok=False, detail="Redis PING returned falsy response")
        return DependencyCheckResult(ok=True, detail="PING succeeded")
    except Exception as exc:
        logger.error("Redis 连通性自检失败: %s", exc)
        return DependencyCheckResult(ok=False, detail=f"{type(exc).__name__}: {exc}")


async def run_seed_init() -> SeedInitSummary:
    """执行底座连通性自检与幂等初始化流程, 结束时优雅释放连接池。"""
    settings = get_settings()
    try:
        pg_result, redis_result = await asyncio.gather(
            _check_postgres(),
            _check_redis(),
        )
        all_ready = pg_result.ok and redis_result.ok
        seed_tasks: list[str] = []

        return SeedInitSummary(
            service=settings.APP_NAME,
            version=settings.APP_VERSION,
            env=settings.APP_ENV,
            executed_at=datetime.now(UTC).isoformat(),
            postgres=pg_result,
            redis=redis_result,
            seed_tasks_executed=seed_tasks,
            ready=all_ready,
        )
    finally:
        await dispose_engine()
        await close_redis_client()


def main() -> int:
    """命令行入口: 打印 JSON 初始化摘要并返回退出码。"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    summary = asyncio.run(run_seed_init())
    sys.stdout.write(f"{json.dumps(asdict(summary), ensure_ascii=False, indent=2)}\n")
    return 0 if summary.ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
