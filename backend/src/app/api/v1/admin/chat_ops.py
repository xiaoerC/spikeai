"""管理后台对话会话与分支感知只读审计路由 (`/api/v1/admin/chats/*`)。

严格限定只读审计, 绝不暴露任何修改或删除用户消息的写端点。

Usage:
    from app.api.v1.admin.chat_ops import router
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
from app.schemas.admin_content import AdminChatSessionItemOut, AdminChatTranscriptOut
from app.services import admin_content_service

router = APIRouter(prefix="/chats", tags=["admin-chats"])


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


@router.get(
    "/sessions",
    response_model=ApiResponse[PaginatedData[AdminChatSessionItemOut]],
    summary="只读分页查询全站对话会话",
)
async def list_chat_sessions(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:chat:read"))],
    user_id: Annotated[uuid.UUID | None, Query()] = None,
    character_id: Annotated[uuid.UUID | None, Query()] = None,
    keyword: Annotated[str | None, Query(max_length=128)] = None,
    is_archived: Annotated[bool | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ApiResponse[PaginatedData[AdminChatSessionItemOut]]:
    """按用户、角色卡、关键词与归档状态分页查询全站对话会话元数据。"""
    data = await admin_content_service.list_chat_sessions(
        db,
        user_id=user_id,
        character_id=character_id,
        keyword=keyword,
        is_archived=is_archived,
        page=page,
        page_size=page_size,
    )
    return ok(data=data, request_id=_request_id(request))


@router.get(
    "/sessions/{session_id}/transcript",
    response_model=ApiResponse[AdminChatTranscriptOut],
    summary="只读查看会话指定分支或活跃分支的完整对话记录",
)
async def get_chat_session_transcript(
    session_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:chat:read"))],
    branch_id: Annotated[uuid.UUID | None, Query()] = None,
) -> ApiResponse[AdminChatTranscriptOut]:
    """按 DAG 剧情分支只读展开完整有序对话记录、上下文追踪与 Token/计费元数据。"""
    data = await admin_content_service.get_chat_session_transcript(
        db,
        session_id,
        branch_id=branch_id,
    )
    return ok(data=data, request_id=_request_id(request))


__all__ = ["router"]
