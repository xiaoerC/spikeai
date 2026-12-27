"""角色市场、详情、创作者工坊、导入导出、互动评论与打赏 REST API 路由。

静态路径统一注册于动态 /{character_id} 路由之前; 全量 JSON 响应均绑定具名 ApiResponse 模型。

Usage:
    from app.api.v1.character import router as character_router
"""

from __future__ import annotations

import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.upload import read_upload_bytes_limited
from app.api.v1.wallet import require_idempotency_key
from app.core.audit import extract_request_id
from app.core.database import get_async_db
from app.core.response import ApiResponse, PaginatedData, ok
from app.core.security import get_current_user, get_optional_user
from app.models.user import User
from app.schemas.character import (
    CharacterCommentCreateRequest,
    CharacterCommentData,
    CharacterCommentDeleteData,
    CharacterCommentSort,
    CharacterCreateRequest,
    CharacterDeleteData,
    CharacterDetailData,
    CharacterExportFormat,
    CharacterImportData,
    CharacterListItem,
    CharacterMarketSummaryData,
    CharacterSort,
    CharacterSpecVersion,
    CharacterStatusUpdateRequest,
    CharacterTipData,
    CharacterTipLeaderboardData,
    CharacterTipRequest,
    CharacterUpdateRequest,
    CreatorEditableStatus,
    ProloguePreviewData,
    ProloguePreviewRequest,
    RateCharacterData,
    RateCharacterRequest,
    ToggleFavoriteData,
    ToggleFollowData,
    ToggleLikeData,
)
from app.services.character_interaction_service import CharacterInteractionService
from app.services.character_service import CharacterService

router = APIRouter(prefix="/characters", tags=["characters"])

DbDep = Annotated[AsyncSession, Depends(get_async_db)]
UserDep = Annotated[User, Depends(get_current_user)]
OptUserDep = Annotated[User | None, Depends(get_optional_user)]
IdemDep = Annotated[str, Depends(require_idempotency_key)]


def _request_id(request: Request) -> str | None:
    """提取请求链路追踪 ID, 空值归一为 None。"""
    return extract_request_id(request) or None


def _parse_tag_query(raw_values: list[str] | None) -> list[str]:
    """兼容逗号分隔与重复 Query 参数的标签数组解析器。"""
    if not raw_values:
        return []
    parsed: list[str] = []
    seen: set[str] = set()
    for item in raw_values:
        for piece in item.split(","):
            if (cleaned := piece.strip()) and cleaned not in seen:
                seen.add(cleaned)
                parsed.append(cleaned)
    return parsed


def _build_download_headers(filename: str) -> dict[str, str]:
    """构造兼容非 ASCII 角色名的 RFC 5987 下载响应头。"""
    ascii_safe = "".join(ch if ch.isascii() and ch not in '"\\;' else "_" for ch in filename)
    fallback = ascii_safe.strip("_") or "character_card"
    return {
        "Content-Disposition": (
            f'attachment; filename="{fallback}"; filename*=UTF-8\'\'{quote(filename, safe="")}'
        ),
        "X-Content-Type-Options": "nosniff",
    }


@router.get(
    "/summary",
    response_model=ApiResponse[CharacterMarketSummaryData],
    summary="获取角色广场分区计数与热门标签摘要",
)
async def get_character_market_summary(
    request: Request, db: DbDep
) -> ApiResponse[CharacterMarketSummaryData]:
    """实时统计公开角色广场的剧情卡/绅士卡数量与 Top 热门标签。"""
    data = await CharacterService.get_market_summary(db)
    return ok(data=data, request_id=_request_id(request))


@router.get(
    "", response_model=ApiResponse[PaginatedData[CharacterListItem]],
    summary="分页检索角色市场或本人创作者工坊",
)
async def list_characters(
    request: Request, db: DbDep, current_user: OptUserDep,
    keyword: Annotated[str | None, Query(max_length=120)] = None,
    category: Annotated[str | None, Query(max_length=32)] = None,
    is_nsfw: Annotated[bool | None, Query()] = None,
    include_tags: Annotated[list[str] | None, Query()] = None,
    exclude_tags: Annotated[list[str] | None, Query()] = None,
    sort: Annotated[CharacterSort, Query()] = "hot",
    creator_id: Annotated[uuid.UUID | None, Query()] = None,
    creator_name: Annotated[str | None, Query(max_length=64)] = None,
    character_id: Annotated[uuid.UUID | None, Query()] = None,
    only_following: Annotated[bool, Query()] = False,
    only_favorited: Annotated[bool, Query()] = False,
    mine: Annotated[bool, Query()] = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ApiResponse[PaginatedData[CharacterListItem]]:
    """检索公开角色市场或本人创作者工坊, 支持分区、收藏、精确查找与三态标签筛选。"""
    data = await CharacterService.list_characters(
        db, current_user=current_user, keyword=keyword, category=category, is_nsfw=is_nsfw,
        include_tags=_parse_tag_query(include_tags), exclude_tags=_parse_tag_query(exclude_tags),
        sort=sort, creator_id=creator_id, creator_name=creator_name, character_id=character_id,
        only_following=only_following, only_favorited=only_favorited,
        mine=mine, page=page, page_size=page_size,
    )
    return ok(data=data, request_id=_request_id(request))


@router.post("", response_model=ApiResponse[CharacterDetailData], summary="新建角色卡")
async def create_character(
    request: Request, payload: CharacterCreateRequest, current_user: UserDep, db: DbDep
) -> ApiResponse[CharacterDetailData]:
    """创作者创建角色卡并同步初始化指标行。"""
    data = await CharacterService.create_character(db, current_user, payload)
    return ok(data=data, message="角色卡创建成功", request_id=_request_id(request))


@router.post(
    "/import", response_model=ApiResponse[CharacterImportData],
    summary="导入 SillyTavern V2/V3 PNG 或 JSON 角色卡",
)
async def import_character_card(
    request: Request, current_user: UserDep, db: DbDep,
    file: Annotated[UploadFile, File(description="SillyTavern PNG 或 JSON 角色卡文件")],
    category: Annotated[str, Form(max_length=32)] = "fantasy",
    is_nsfw: Annotated[bool, Form()] = False,
    status: Annotated[CreatorEditableStatus, Form()] = "draft",
) -> ApiResponse[CharacterImportData]:
    """解析角色卡, 安全存封面并将内嵌 character_book 写入单轨世界书表。"""
    raw_bytes = await read_upload_bytes_limited(file)
    data = await CharacterService.import_character_card(
        db, current_user, raw_bytes=raw_bytes, filename=file.filename or "",
        category=category, is_nsfw=is_nsfw, status=status,
    )
    return ok(data=data, message="角色卡导入成功", request_id=_request_id(request))


@router.post(
    "/prologue/preview", response_model=ApiResponse[ProloguePreviewData],
    summary="生成规范化安全序言 HTML 预览片段",
)
async def preview_prologue_html(
    request: Request, payload: ProloguePreviewRequest, _current_user: UserDep
) -> ApiResponse[ProloguePreviewData]:
    """根据结构化人设无外部依赖生成经 HTML 转义的安全序言展示片段。"""
    return ok(
        data=CharacterInteractionService.preview_prologue(payload),
        request_id=_request_id(request),
    )


@router.post(
    "/creators/{creator_id}/follow", response_model=ApiResponse[ToggleFollowData],
    summary="关注或取消关注角色创作者",
)
async def toggle_follow_creator(
    request: Request, creator_id: uuid.UUID, current_user: UserDep, db: DbDep
) -> ApiResponse[ToggleFollowData]:
    """切换关注状态 (严禁自关注) 并返回最新真实粉丝数。"""
    data = await CharacterInteractionService.toggle_follow_creator(db, creator_id, current_user)
    return ok(data=data, request_id=_request_id(request))


@router.get(
    "/{character_id}", response_model=ApiResponse[CharacterDetailData], summary="获取角色卡完整详情"
)
async def get_character_detail(
    request: Request, character_id: uuid.UUID, db: DbDep, current_user: OptUserDep
) -> ApiResponse[CharacterDetailData]:
    """返回角色详情、实时指标、真实创作者粉丝数与访问者互动态, 并累加浏览量。"""
    data = await CharacterService.get_character_detail(db, character_id, current_user=current_user)
    return ok(data=data, request_id=_request_id(request))


@router.put(
    "/{character_id}", response_model=ApiResponse[CharacterDetailData], summary="更新自有角色卡信息"
)
async def update_character(
    request: Request, character_id: uuid.UUID, payload: CharacterUpdateRequest,
    current_user: UserDep, db: DbDep,
) -> ApiResponse[CharacterDetailData]:
    """创作者局部更新自有角色卡设定。"""
    data = await CharacterService.update_character(db, character_id, current_user, payload)
    return ok(data=data, message="角色卡更新成功", request_id=_request_id(request))


@router.patch(
    "/{character_id}/status", response_model=ApiResponse[CharacterDetailData],
    summary="切换自有角色卡发布状态",
)
async def update_character_status(
    request: Request, character_id: uuid.UUID, payload: CharacterStatusUpdateRequest,
    current_user: UserDep, db: DbDep,
) -> ApiResponse[CharacterDetailData]:
    """在 draft/published/private 间合法切换, 封禁状态禁止创作者自助恢复。"""
    data = await CharacterService.update_character_status(db, character_id, current_user, payload)
    return ok(data=data, message="角色状态已更新", request_id=_request_id(request))


@router.delete(
    "/{character_id}", response_model=ApiResponse[CharacterDeleteData], summary="软删除自有角色卡"
)
async def delete_character(
    request: Request, character_id: uuid.UUID, current_user: UserDep, db: DbDep
) -> ApiResponse[CharacterDeleteData]:
    """将自有角色卡标记为 deleted 状态。"""
    data = await CharacterService.delete_character(db, character_id, current_user)
    return ok(data=data, message="角色卡已删除", request_id=_request_id(request))


@router.get(
    "/{character_id}/export",
    response_class=Response,
    responses={
        200: {
            "description": "SillyTavern V2/V3 角色卡 PNG 或 JSON 下载流",
            "content": {
                "image/png": {},
                "application/octet-stream": {},
            },
        }
    },
    summary="导出 SillyTavern V2/V3 PNG 或 JSON 角色卡",
)
async def export_character_card(
    character_id: uuid.UUID, db: DbDep, current_user: OptUserDep,
    export_format: Annotated[CharacterExportFormat, Query(alias="format")] = "png",
    spec: Annotated[CharacterSpecVersion, Query()] = "v3",
) -> Response:
    """防 IDOR 无损导出角色卡及关联单轨世界书二进制流。"""
    content, media_type, filename = await CharacterService.export_character_card(
        db, character_id, current_user=current_user, export_format=export_format, spec_version=spec
    )
    return Response(
        content=content, media_type=media_type, headers=_build_download_headers(filename)
    )


@router.post(
    "/{character_id}/like", response_model=ApiResponse[ToggleLikeData],
    summary="点赞或取消点赞公开角色",
)
async def toggle_like_character(
    request: Request, character_id: uuid.UUID, current_user: UserDep, db: DbDep
) -> ApiResponse[ToggleLikeData]:
    """切换点赞状态并原子维护点赞数与综合热度分。"""
    data = await CharacterInteractionService.toggle_like(db, character_id, current_user)
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "/{character_id}/favorite", response_model=ApiResponse[ToggleFavoriteData],
    summary="收藏或取消收藏公开角色",
)
async def toggle_favorite_character(
    request: Request, character_id: uuid.UUID, current_user: UserDep, db: DbDep
) -> ApiResponse[ToggleFavoriteData]:
    """切换收藏状态并原子维护收藏数与综合热度分。"""
    data = await CharacterInteractionService.toggle_favorite(db, character_id, current_user)
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "/{character_id}/rate", response_model=ApiResponse[RateCharacterData],
    summary="对公开角色进行 1-5 星评分",
)
async def rate_character(
    request: Request, character_id: uuid.UUID, payload: RateCharacterRequest,
    current_user: UserDep, db: DbDep,
) -> ApiResponse[RateCharacterData]:
    """提交或修改 1-5 星评分并精确更新总评分人数与总分。"""
    data = await CharacterInteractionService.rate_character(
        db, character_id, current_user, payload.rating
    )
    return ok(data=data, message="评分成功", request_id=_request_id(request))


@router.get(
    "/{character_id}/comments", response_model=ApiResponse[PaginatedData[CharacterCommentData]],
    summary="分页查询角色卡评论列表",
)
async def list_character_comments(
    request: Request, character_id: uuid.UUID, db: DbDep, current_user: OptUserDep,
    sort: Annotated[CharacterCommentSort, Query()] = "latest",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ApiResponse[PaginatedData[CharacterCommentData]]:
    """分页返回未删除评论, 支持最新/最早排序并遵循角色可见性防 IDOR 保护。"""
    data = await CharacterInteractionService.list_comments(
        db, character_id, current_user=current_user, sort=sort, page=page, page_size=page_size
    )
    return ok(data=data, request_id=_request_id(request))


@router.get(
    "/{character_id}/tips",
    response_model=ApiResponse[CharacterTipLeaderboardData],
    summary="获取角色卡真实打赏榜",
)
async def list_character_tips(
    request: Request, character_id: uuid.UUID, db: DbDep, current_user: OptUserDep,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> ApiResponse[CharacterTipLeaderboardData]:
    """实时从不可变资金流水账本聚合角色卡打赏排行榜。"""
    data = await CharacterInteractionService.list_tip_leaderboard(
        db, character_id, current_user=current_user, limit=limit
    )
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "/{character_id}/comments", response_model=ApiResponse[CharacterCommentData],
    summary="发表角色卡评论或回复",
)
async def create_character_comment(
    request: Request, character_id: uuid.UUID, payload: CharacterCommentCreateRequest,
    current_user: UserDep, db: DbDep,
) -> ApiResponse[CharacterCommentData]:
    """在公开角色卡下发表评论并原子累加有效评论数。"""
    data = await CharacterInteractionService.create_comment(
        db, character_id, current_user, payload
    )
    return ok(data=data, message="评论发表成功", request_id=_request_id(request))


@router.delete(
    "/{character_id}/comments/{comment_id}", response_model=ApiResponse[CharacterCommentDeleteData],
    summary="软删除角色卡评论",
)
async def delete_character_comment(
    request: Request, character_id: uuid.UUID, comment_id: uuid.UUID,
    current_user: UserDep, db: DbDep,
) -> ApiResponse[CharacterCommentDeleteData]:
    """仅评论作者或角色创作者可软删除评论并同步递减评论数。"""
    data = await CharacterInteractionService.delete_comment(
        db, character_id, comment_id, current_user
    )
    return ok(data=data, message="评论已删除", request_id=_request_id(request))


@router.post(
    "/{character_id}/tip", response_model=ApiResponse[CharacterTipData],
    summary="打赏公开角色卡创作者",
)
async def tip_character(
    request: Request, character_id: uuid.UUID, payload: CharacterTipRequest,
    current_user: UserDep, db: DbDep, idempotency_key: IdemDep,
) -> ApiResponse[CharacterTipData]:
    """强制校验 Idempotency-Key, 透传 CSO 90/10 分成钱包并累加角色获赏总额。"""
    data = await CharacterInteractionService.tip_character(
        db, character_id, current_user, payload, idempotency_key
    )
    return ok(data=data, message="打赏成功", request_id=_request_id(request))


__all__ = ["router"]
