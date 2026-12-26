"""管理后台系统酒馆预设、防 ReDoS 正则沙箱与世界书治理路由 (`/api/v1/admin/tavern/*`)。

覆盖系统级酒馆预设版本化管理、0.2s 超时防 ReDoS 正则测试以及全站单轨世界书合规审查。

Usage:
    from app.api.v1.admin.tavern import router
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_db
from app.core.response import ApiResponse, PaginatedData, ok
from app.core.security import RequirePermission
from app.models.admin import AdminUser
from app.schemas.admin_content import (
    AdminRegexSandboxOut,
    AdminRegexSandboxRequest,
    AdminTavernPresetCreateRequest,
    AdminTavernPresetOut,
    AdminTavernPresetUpdateRequest,
    AdminWorldBookItemOut,
    AdminWorldBookVisibilityOut,
    AdminWorldBookVisibilityRequest,
)
from app.schemas.admin_ops import AdminOpsActionAck
from app.services import admin_tavern_service

router = APIRouter(prefix="/tavern", tags=["admin-tavern"])


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


@router.get(
    "/presets",
    response_model=ApiResponse[list[AdminTavernPresetOut]],
    summary="查询系统级酒馆预设列表",
)
async def list_system_presets(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:tavern:read"))],
    is_active: Annotated[bool | None, Query()] = None,
) -> ApiResponse[list[AdminTavernPresetOut]]:
    """查询全部 ``scope='system'`` 系统级酒馆预设配置。"""
    data = await admin_tavern_service.list_system_presets(db, is_active=is_active)
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "/presets",
    response_model=ApiResponse[AdminTavernPresetOut],
    status_code=status.HTTP_201_CREATED,
    summary="新增系统级酒馆预设",
)
async def create_system_preset(
    payload: AdminTavernPresetCreateRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:tavern:write"))],
) -> ApiResponse[AdminTavernPresetOut]:
    """创建系统级酒馆预设 (设为默认时自动清除其他系统预设默认标记) 并写审计。"""
    data = await admin_tavern_service.create_system_preset(
        db,
        operator=operator,
        payload=payload,
        request=request,
    )
    return ok(data=data, message="系统酒馆预设创建成功", request_id=_request_id(request))


@router.put(
    "/presets/{preset_id}",
    response_model=ApiResponse[AdminTavernPresetOut],
    summary="更新系统级酒馆预设 (自动递增版本号)",
)
async def update_system_preset(
    preset_id: uuid.UUID,
    payload: AdminTavernPresetUpdateRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:tavern:write"))],
) -> ApiResponse[AdminTavernPresetOut]:
    """更新系统酒馆预设内容、递增 version 并维护默认预设唯一性。"""
    data = await admin_tavern_service.update_system_preset(
        db,
        operator=operator,
        preset_id=preset_id,
        payload=payload,
        request=request,
    )
    return ok(data=data, message="系统酒馆预设更新成功", request_id=_request_id(request))


@router.delete(
    "/presets/{preset_id}",
    response_model=ApiResponse[AdminOpsActionAck],
    summary="删除系统级酒馆预设",
)
async def delete_system_preset(
    preset_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:tavern:write"))],
) -> ApiResponse[AdminOpsActionAck]:
    """删除系统酒馆预设并记录不可篡改审计日志。"""
    data = await admin_tavern_service.delete_system_preset(
        db,
        operator=operator,
        preset_id=preset_id,
        request=request,
    )
    return ok(data=data, message="系统酒馆预设删除成功", request_id=_request_id(request))


@router.post(
    "/regex/sandbox",
    response_model=ApiResponse[AdminRegexSandboxOut],
    summary="防 ReDoS 正则规则安全沙箱测试 (强制 0.2s 超时)",
)
async def test_regex_sandbox(
    payload: AdminRegexSandboxRequest,
    request: Request,
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:tavern:write"))],
) -> ApiResponse[AdminRegexSandboxOut]:
    """使用 ``regex`` 库强制 0.2 秒超时保护测试正则匹配与替换效果。"""
    data = await admin_tavern_service.test_regex_sandbox(payload)
    msg = "正则匹配触发安全超时拦截" if data.timed_out else "正则沙箱测试完成"
    return ok(data=data, message=msg, request_id=_request_id(request))


@router.get(
    "/worldbooks",
    response_model=ApiResponse[PaginatedData[AdminWorldBookItemOut]],
    summary="分页查询全站单轨世界书清单与词条统计",
)
async def list_worldbooks(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:tavern:read"))],
    keyword: Annotated[str | None, Query(max_length=128)] = None,
    is_public: Annotated[bool | None, Query()] = None,
    owner_user_id: Annotated[uuid.UUID | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ApiResponse[PaginatedData[AdminWorldBookItemOut]]:
    """分页检索全站单轨世界书及其总词条数、启用词条数与向量化完成度。"""
    data = await admin_tavern_service.list_worldbooks(
        db,
        keyword=keyword,
        is_public=is_public,
        owner_user_id=owner_user_id,
        page=page,
        page_size=page_size,
    )
    return ok(data=data, request_id=_request_id(request))


@router.patch(
    "/worldbooks/{worldbook_id}/visibility",
    response_model=ApiResponse[AdminWorldBookVisibilityOut],
    summary="运营调整世界书公开合规状态",
)
async def update_worldbook_visibility(
    worldbook_id: uuid.UUID,
    payload: AdminWorldBookVisibilityRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:tavern:write"))],
) -> ApiResponse[AdminWorldBookVisibilityOut]:
    """调整世界书公开/私有状态并递增缓存版本号, 同步写入审计日志。"""
    data = await admin_tavern_service.update_worldbook_visibility(
        db,
        operator=operator,
        worldbook_id=worldbook_id,
        payload=payload,
        request=request,
    )
    msg = "世界书已设为公开可见" if data.is_public else "世界书已合规下架为私有"
    return ok(data=data, message=msg, request_id=_request_id(request))


__all__ = ["router"]
