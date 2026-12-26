"""存活探针与就绪探针强类型 Pydantic v2 响应模型。

Usage:
    from app.schemas.health import HealthData, ReadyData, ReadyDependency
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class HealthData(BaseModel):
    """进程存活探针 (`/api/v1/health`) 响应载荷。"""

    status: Literal["ok"] = Field(default="ok", description="进程存活状态")
    service: str = Field(description="服务名称")
    version: str = Field(description="服务版本号")
    env: str = Field(description="当前运行环境")
    timestamp: datetime = Field(description="探针响应时间 (UTC)")


class ReadyDependency(BaseModel):
    """单个核心基础设施依赖的实时探活状态。"""

    status: Literal["ok", "error"] = Field(description="依赖连通状态")
    latency_ms: float = Field(ge=0.0, description="探活往返耗时 (毫秒)")
    detail: str | None = Field(default=None, description="附加诊断信息或异常摘要")


class ReadyData(BaseModel):
    """服务就绪探针 (`/api/v1/ready`) 响应载荷。"""

    status: Literal["ready", "degraded"] = Field(description="服务整体就绪状态")
    service: str = Field(description="服务名称")
    version: str = Field(description="服务版本号")
    timestamp: datetime = Field(description="探针响应时间 (UTC)")
    postgres: ReadyDependency = Field(description="PostgreSQL 探活状态")
    redis: ReadyDependency = Field(description="Redis 探活状态")


__all__ = ["HealthData", "ReadyData", "ReadyDependency"]
