"""C 端当前用户资料读写与邀请统计 REST API 路由。

Usage:
    from app.api.v1.user import router as user_router
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import extract_request_id
from app.core.database import get_async_db
from app.core.response import ApiResponse, ok
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.user import InviteSummaryData, UpdateProfileRequest, UserProfileData
from app.services.user_service import UserService, build_user_profile_data

router = APIRouter(prefix="/users", tags=["users"])


def _request_id(request: Request) -> str | None:
    """提取请求链路追踪 ID, 空值归一为 None。"""
    rid = extract_request_id(request)
    return rid or None


@router.get(
    "/me",
    response_model=ApiResponse[UserProfileData],
    summary="获取当前用户资料与余额快照",
)
async def get_my_profile(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
) -> ApiResponse[UserProfileData]:
    """返回当前登录用户的资料、成长等级与双币余额快照。"""
    return ok(
        data=build_user_profile_data(current_user),
        request_id=_request_id(request),
    )


@router.patch(
    "/me",
    response_model=ApiResponse[UserProfileData],
    summary="更新当前用户公开资料",
)
async def update_my_profile(
    request: Request,
    payload: UpdateProfileRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[UserProfileData]:
    """更新昵称、头像或个人简介并返回最新用户快照。"""
    data = await UserService.update_profile(db, current_user.id, payload)
    return ok(data=data, message="资料更新成功", request_id=_request_id(request))


@router.get(
    "/me/invites",
    response_model=ApiResponse[InviteSummaryData],
    summary="获取当前用户邀请裂变统计",
)
async def get_my_invites(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[InviteSummaryData]:
    """返回当前用户的专属邀请码、已邀请人数及累计星元奖励。"""
    data = await UserService.get_invite_summary(db, current_user)
    return ok(data=data, request_id=_request_id(request))


__all__ = ["router"]
