"""社区榜单、创作者公开主页、题材专题与公开系统预设广场 REST API 路由。

全部读取接口支持访客公开浏览并按需识别登录态 (如是否已关注创作者)。

Usage:
    from app.api.v1.community import router as community_router
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import extract_request_id
from app.core.database import get_async_db
from app.core.response import ApiResponse, ok
from app.core.security import get_optional_user
from app.models.user import User
from app.schemas.community import (
    CommunityLeaderboardsData,
    CommunityTagsDirectoryData,
    CreatorPublicProfileData,
    LeaderboardPeriod,
    PublicTavernPresetListData,
)
from app.services.community_service import CommunityService

router = APIRouter(prefix="/community", tags=["community"])
DbDep = Annotated[AsyncSession, Depends(get_async_db)]
OptUserDep = Annotated[User | None, Depends(get_optional_user)]


def _request_id(request: Request) -> str | None:
    """提取请求链路追踪 ID, 空值归一为 None。"""
    return extract_request_id(request) or None


@router.get(
    "/leaderboards",
    response_model=ApiResponse[CommunityLeaderboardsData],
    summary="获取社区角色热度榜、畅聊榜与创作者榜",
)
async def get_community_leaderboards(
    request: Request,
    db: DbDep,
    period: Annotated[LeaderboardPeriod, Query()] = "all",
    limit: Annotated[int, Query(ge=1, le=50)] = 12,
) -> ApiResponse[CommunityLeaderboardsData]:
    """实时从 PostgreSQL 聚合角色与创作者多维度榜单。"""
    data = await CommunityService.get_leaderboards(db, period=period, limit=limit)
    return ok(data=data, request_id=_request_id(request))


@router.get(
    "/creators/{creator_id}",
    response_model=ApiResponse[CreatorPublicProfileData],
    summary="获取创作者公开主页与代表作品",
)
async def get_creator_public_profile(
    request: Request,
    creator_id: uuid.UUID,
    db: DbDep,
    current_user: OptUserDep,
) -> ApiResponse[CreatorPublicProfileData]:
    """查询创作者公开资料、真实粉丝数、关注态及全部已上架作品。"""
    data = await CommunityService.get_creator_profile(db, creator_id, current_user=current_user)
    return ok(data=data, request_id=_request_id(request))


@router.get(
    "/tags",
    response_model=ApiResponse[CommunityTagsDirectoryData],
    summary="获取全站题材专题与热门标签目录",
)
async def get_community_tags_directory(
    request: Request,
    db: DbDep,
) -> ApiResponse[CommunityTagsDirectoryData]:
    """实时统计全部公开角色的题材分类与热门标签作品分布。"""
    data = await CommunityService.get_tags_directory(db)
    return ok(data=data, request_id=_request_id(request))


@router.get(
    "/presets",
    response_model=ApiResponse[PublicTavernPresetListData],
    summary="公开浏览系统内置酒馆预设广场",
)
async def list_public_system_presets(
    request: Request,
    db: DbDep,
) -> ApiResponse[PublicTavernPresetListData]:
    """只读返回全部已启用的系统级酒馆预设。"""
    data = await CommunityService.list_public_system_presets(db)
    return ok(data=data, request_id=_request_id(request))


__all__ = ["router"]
