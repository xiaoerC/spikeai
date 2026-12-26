"""管理后台角色卡审核治理路由 (`/api/v1/admin/characters/*`)。

覆盖全站角色卡多维筛选、完整详情查看与审核状态流转 (approve / ban / restore_draft)。

Usage:
    from app.api.v1.admin.character import router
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
from app.schemas.admin_content import (
    AdminCharacterDetailOut,
    AdminCharacterItemOut,
    AdminCharacterReviewOut,
    AdminCharacterReviewRequest,
    CharacterStatus,
)
from app.services import admin_content_service

router = APIRouter(prefix="/characters", tags=["admin-characters"])


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


@router.get(
    "",
    response_model=ApiResponse[PaginatedData[AdminCharacterItemOut]],
    summary="分页查询全站角色卡列表",
)
async def list_characters(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:character:read"))],
    keyword: Annotated[str | None, Query(max_length=128)] = None,
    status_filter: Annotated[CharacterStatus | None, Query(alias="status")] = None,
    category: Annotated[str | None, Query(max_length=32)] = None,
    is_nsfw: Annotated[bool | None, Query()] = None,
    creator_id: Annotated[uuid.UUID | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ApiResponse[PaginatedData[AdminCharacterItemOut]]:
    """按关键词、状态、分类、NSFW 与创作者分页检索全站角色卡。"""
    data = await admin_content_service.list_characters(
        db,
        keyword=keyword,
        status=status_filter,
        category=category,
        is_nsfw=is_nsfw,
        creator_id=creator_id,
        page=page,
        page_size=page_size,
    )
    return ok(data=data, request_id=_request_id(request))


@router.get(
    "/{character_id}",
    response_model=ApiResponse[AdminCharacterDetailOut],
    summary="查看角色卡完整审核详情",
)
async def get_character_detail(
    character_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:character:read"))],
) -> ApiResponse[AdminCharacterDetailOut]:
    """返回指定角色卡的完整设定正文、审核状态与聚合热度指标。"""
    data = await admin_content_service.get_character_detail(db, character_id)
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "/{character_id}/review",
    response_model=ApiResponse[AdminCharacterReviewOut],
    summary="执行角色卡审核动作 (通过上架 / 违规封禁 / 退回草稿)",
)
async def review_character(
    character_id: uuid.UUID,
    payload: AdminCharacterReviewRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:character:review"))],
) -> ApiResponse[AdminCharacterReviewOut]:
    """流转角色卡审核状态并同事务落盘不可篡改审计日志。"""
    data = await admin_content_service.review_character(
        db,
        operator=operator,
        character_id=character_id,
        payload=payload,
        request=request,
    )
    return ok(data=data, message="角色卡审核状态已更新", request_id=_request_id(request))


__all__ = ["router"]
