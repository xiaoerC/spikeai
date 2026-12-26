"""管理后台实时运营仪表盘路由 (`/api/v1/admin/dashboard/*`)。

全量指标均经服务层实时 SQL 聚合输出, 严禁硬编码或伪造统计数字。

Usage:
    from app.api.v1.admin.dashboard import router
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_db
from app.core.response import ApiResponse, ok
from app.core.security import RequirePermission
from app.models.admin import AdminUser
from app.schemas.admin_ops import AdminDashboardOverviewOut
from app.services import admin_ops_service

router = APIRouter(prefix="/dashboard", tags=["admin-dashboard"])


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


@router.get(
    "/overview",
    response_model=ApiResponse[AdminDashboardOverviewOut],
    summary="获取实时聚合的运营总览指标与近 7 日趋势",
)
async def get_dashboard_overview(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:dashboard:read"))],
) -> ApiResponse[AdminDashboardOverviewOut]:
    """返回全站用户、角色卡、对话、双币流通、在线模型渠道与近 7 日趋势聚合指标。"""
    data = await admin_ops_service.get_dashboard_overview(db)
    return ok(data=data, request_id=_request_id(request))


__all__ = ["router"]
