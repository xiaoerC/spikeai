"""Pydantic v2 强类型数据契约包导出。"""

from __future__ import annotations

from app.schemas.common import ApiResponse, PaginatedData
from app.schemas.health import HealthData, ReadyData, ReadyDependency

__all__ = [
    "ApiResponse",
    "HealthData",
    "PaginatedData",
    "ReadyData",
    "ReadyDependency",
]
