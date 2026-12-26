"""管理后台 C 端用户治理路由 (`/api/v1/admin/c-users/*`)。

提供 C 端用户分页检索、完整档案查看及带即时令牌吊销与审计闭环的账号启停能力。

Usage:
    from app.api.v1.admin.c_user import router
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_db
from app.core.response import ApiResponse, PaginatedData, ok
from app.core.security import RequirePermission
from app.models.admin import AdminUser
from app.schemas.admin_ops import (
    AdminCUserDetailOut,
    AdminCUserItemOut,
    AdminCUserStatusOut,
    AdminCUserStatusUpdateRequest,
    CUserStatus,
)
from app.services import admin_ops_service

router = APIRouter(prefix="/c-users", tags=["admin-c-users"])


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


@router.get(
    "",
    response_model=ApiResponse[PaginatedData[AdminCUserItemOut]],
    summary="分页筛选 C 端用户列表",
)
async def list_c_users(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:user:read"))],
    keyword: Annotated[str | None, Query(max_length=128)] = None,
    status_filter: Annotated[CUserStatus | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ApiResponse[PaginatedData[AdminCUserItemOut]]:
    """按邮箱/昵称关键词与状态分页检索 C 端用户及其资料与双币余额。"""
    data = await admin_ops_service.list_c_users(
        db,
        keyword=keyword,
        status=status_filter,
        page=page,
        page_size=page_size,
    )
    return ok(data=data, request_id=_request_id(request))


@router.get(
    "/{user_id}",
    response_model=ApiResponse[AdminCUserDetailOut],
    summary="查看 C 端用户完整档案",
)
async def get_c_user_detail(
    user_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:user:read"))],
) -> ApiResponse[AdminCUserDetailOut]:
    """返回指定 C 端用户的基础信息、成长资料、钱包余额及创作/会话统计。"""
    data = await admin_ops_service.get_c_user_detail(db, user_id)
    return ok(data=data, request_id=_request_id(request))


@router.patch(
    "/{user_id}/status",
    response_model=ApiResponse[AdminCUserStatusOut],
    summary="启用或禁用 C 端用户账号",
)
async def update_c_user_status(
    user_id: uuid.UUID,
    payload: AdminCUserStatusUpdateRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:user:write"))],
) -> ApiResponse[AdminCUserStatusOut]:
    """变更 C 端账号状态; 禁用时递增 token_version 强制踢下线并写入审计日志。"""
    data = await admin_ops_service.update_c_user_status(
        db,
        operator=operator,
        user_id=user_id,
        payload=payload,
        request=request,
    )
    msg = "用户已禁用并吊销全部登录会话" if data.status == "disabled" else "用户账号已恢复启用"
    return ok(data=data, message=msg, request_id=_request_id(request))


__all__ = ["router"]
