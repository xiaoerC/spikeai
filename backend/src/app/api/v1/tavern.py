"""C 端酒馆预设 CRUD 与受控防 ReDoS 正则测试 REST API 路由。

全部端点强制 C 端用户认证; 用户仅可增删改本人 ``scope='user'`` 预设,
严禁篡改系统预设 (``scope='system'``) 或他人私有预设。

Usage:
    from app.api.v1.tavern import router as tavern_router
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import extract_request_id
from app.core.database import get_async_db
from app.core.response import ApiResponse, ok
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.tavern import (
    RegexTestRequest,
    RegexTestResult,
    TavernPresetCreateRequest,
    TavernPresetData,
    TavernPresetDeleteData,
    TavernPresetListData,
    TavernPresetUpdateRequest,
)
from app.services.tavern.preset_service import TavernPresetService
from app.services.tavern.safe_regex import test_safe_regex_script

router = APIRouter(prefix="/tavern", tags=["tavern"])


def _request_id(request: Request) -> str | None:
    """提取链路追踪 ID, 空串归一为 ``None``。"""
    rid = extract_request_id(request)
    return rid or None


@router.get(
    "/presets",
    response_model=ApiResponse[TavernPresetListData],
    summary="查询可用的系统酒馆预设与本人自定义预设",
)
async def list_tavern_presets(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[TavernPresetListData]:
    """返回已启用的系统内置预设以及当前登录用户本人创建的自定义预设列表。"""
    data = await TavernPresetService.list_presets(db, current_user.id)
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "/presets",
    response_model=ApiResponse[TavernPresetData],
    status_code=status.HTTP_201_CREATED,
    summary="创建用户自定义酒馆预设",
)
async def create_tavern_preset(
    request: Request,
    payload: TavernPresetCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[TavernPresetData]:
    """创建归属当前用户的 ``scope='user'`` 预设并写入版本 1 缓存。"""
    data = await TavernPresetService.create_user_preset(db, current_user.id, payload)
    return ok(data=data, message="创建成功", request_id=_request_id(request))


@router.get(
    "/presets/{preset_id}",
    response_model=ApiResponse[TavernPresetData],
    summary="查询单个酒馆预设详情",
)
async def get_tavern_preset(
    request: Request,
    preset_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[TavernPresetData]:
    """按 ID 查询启用的系统预设或本人自定义预设 (Redis 版本缓存优先)。"""
    data = await TavernPresetService.get_preset(db, preset_id, current_user.id)
    return ok(data=data, request_id=_request_id(request))


@router.put(
    "/presets/{preset_id}",
    response_model=ApiResponse[TavernPresetData],
    summary="更新本人自定义酒馆预设",
)
async def update_tavern_preset(
    request: Request,
    preset_id: uuid.UUID,
    payload: TavernPresetUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[TavernPresetData]:
    """更新本人自定义预设并单调递增版本号; 系统预设或他人预设一律拒绝 (HTTP 403)。"""
    data = await TavernPresetService.update_user_preset(db, preset_id, current_user.id, payload)
    return ok(data=data, message="更新成功", request_id=_request_id(request))


@router.delete(
    "/presets/{preset_id}",
    response_model=ApiResponse[TavernPresetDeleteData],
    summary="删除本人自定义酒馆预设",
)
async def delete_tavern_preset(
    request: Request,
    preset_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[TavernPresetDeleteData]:
    """删除本人自定义预设并失效版本缓存; 系统预设或他人预设一律拒绝 (HTTP 403)。"""
    data = await TavernPresetService.delete_user_preset(db, preset_id, current_user.id)
    return ok(data=data, message="删除成功", request_id=_request_id(request))


@router.post(
    "/regex/test",
    response_model=ApiResponse[RegexTestResult],
    summary="受控防 ReDoS 正则表达式在线测试",
)
async def test_tavern_regex(
    request: Request,
    payload: RegexTestRequest,
    _current_user: Annotated[User, Depends(get_current_user)],
) -> ApiResponse[RegexTestResult]:
    """在工作线程与 0.2 秒超时隔离保护下验证酒馆正则匹配与替换效果。"""
    result = await asyncio.to_thread(
        test_safe_regex_script,
        pattern=payload.pattern,
        replacement=payload.replacement,
        sample_text=payload.sample_text,
        flags=payload.flags,
    )
    return ok(data=result, request_id=_request_id(request))


__all__ = ["router"]
