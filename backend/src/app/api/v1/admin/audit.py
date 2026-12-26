"""管理后台不可篡改审计日志只读查询路由 (`/api/v1/admin/audit/*`)。

全站严禁暴露任何修改或删除审计日志的端点。

Usage:
    from app.api.v1.admin.audit import router
"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_db
from app.core.response import ApiResponse, PaginatedData, ok
from app.core.security import RequirePermission
from app.models.admin import AdminUser
from app.schemas.admin_audit import AuditLogOut
from app.services import admin_audit_service

router = APIRouter(prefix="/audit", tags=["admin-audit"])


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


@router.get(
    "/logs",
    response_model=ApiResponse[PaginatedData[AuditLogOut]],
    summary="只读分页查询全站不可篡改审计日志",
)
async def list_audit_logs(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:audit:read"))],
    actor_type: Annotated[Literal["client", "admin", "system"] | None, Query()] = None,
    actor_id: Annotated[uuid.UUID | None, Query()] = None,
    action: Annotated[str | None, Query(max_length=128)] = None,
    resource_type: Annotated[str | None, Query(max_length=64)] = None,
    status_filter: Annotated[
        Literal["success", "denied", "failed"] | None,
        Query(alias="status"),
    ] = None,
    request_id: Annotated[str | None, Query(max_length=64)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 20,
) -> ApiResponse[PaginatedData[AuditLogOut]]:
    """按主体、动作、资源类型、状态与链路 ID 分页检索审计日志。"""
    data = await admin_audit_service.list_audit_logs(
        db,
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        status=status_filter,
        request_id=request_id,
        page=page,
        page_size=page_size,
    )
    return ok(data=data, request_id=_request_id(request))


__all__ = ["router"]
