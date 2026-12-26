"""C 端单轨世界书、词条管理、SillyTavern JSON 导入导出与混合召回调试 REST API 路由。

Usage:
    from app.api.v1.world_book import router as world_book_router
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import extract_request_id
from app.core.database import get_async_db
from app.core.response import ApiResponse, PaginatedData, ok
from app.core.security import get_current_user, get_optional_user
from app.models.user import User
from app.schemas.world_book import (
    WorldBookCreateRequest,
    WorldBookDeleteData,
    WorldBookDetailData,
    WorldBookEntryCreateRequest,
    WorldBookEntryData,
    WorldBookEntryUpdateRequest,
    WorldBookExportData,
    WorldBookImportRequest,
    WorldBookRecallResult,
    WorldBookScope,
    WorldBookSummaryData,
    WorldBookTestRecallRequest,
    WorldBookUpdateRequest,
)
from app.services.worldbook.worldbook_service import WorldBookService

router = APIRouter(prefix="/worldbooks", tags=["worldbooks"])


def _request_id(request: Request) -> str | None:
    """提取请求链路追踪 ID, 空值归一为 None。"""
    rid = extract_request_id(request)
    return rid or None


@router.get(
    "",
    response_model=ApiResponse[PaginatedData[WorldBookSummaryData]],
    summary="分页查询世界书列表",
)
async def list_worldbooks(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    current_user: Annotated[User | None, Depends(get_optional_user)],
    scope: Annotated[WorldBookScope, Query(description="查询范围 (mine / public / character)")] = (
        "mine"
    ),
    character_id: Annotated[uuid.UUID | None, Query(description="按绑定角色 ID 筛选")] = None,
    keyword: Annotated[str | None, Query(max_length=120, description="名称或描述关键词")] = None,
    page: Annotated[int, Query(ge=1, description="页码 (从 1 开始)")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="单页条数 (1-100)")] = 20,
) -> ApiResponse[PaginatedData[WorldBookSummaryData]]:
    """按范围分页返回世界书摘要, 私有世界书仅所有者可见。"""
    data = await WorldBookService.list_worldbooks(
        db,
        current_user_id=current_user.id if current_user is not None else None,
        scope=scope,
        character_id=character_id,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "",
    response_model=ApiResponse[WorldBookDetailData],
    summary="创建单轨世界书",
)
async def create_worldbook(
    request: Request,
    payload: WorldBookCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[WorldBookDetailData]:
    """创建独立世界书或绑定至本人名下的角色卡。"""
    data = await WorldBookService.create_worldbook(
        db,
        owner_user_id=current_user.id,
        request=payload,
    )
    return ok(data=data, message="世界书创建成功", request_id=_request_id(request))


@router.post(
    "/import",
    response_model=ApiResponse[WorldBookDetailData],
    summary="导入标准 SillyTavern WorldBook JSON",
)
async def import_worldbook(
    request: Request,
    payload: WorldBookImportRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[WorldBookDetailData]:
    """导入 SillyTavern 世界书 JSON (兼容字典型与数组型 entries)。"""
    data = await WorldBookService.import_sillytavern_worldbook(
        db,
        owner_user_id=current_user.id,
        request=payload,
    )
    return ok(data=data, message="世界书导入成功", request_id=_request_id(request))


@router.get(
    "/{worldbook_id}",
    response_model=ApiResponse[WorldBookDetailData],
    summary="获取世界书详情与词条列表",
)
async def get_worldbook_detail(
    request: Request,
    worldbook_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    current_user: Annotated[User | None, Depends(get_optional_user)],
) -> ApiResponse[WorldBookDetailData]:
    """返回指定世界书及其按插入顺序排列的词条列表 (私有书防越权)。"""
    data = await WorldBookService.get_worldbook_detail(
        db,
        worldbook_id=worldbook_id,
        current_user_id=current_user.id if current_user is not None else None,
    )
    return ok(data=data, request_id=_request_id(request))


@router.put(
    "/{worldbook_id}",
    response_model=ApiResponse[WorldBookDetailData],
    summary="更新世界书元数据",
)
async def update_worldbook(
    request: Request,
    worldbook_id: uuid.UUID,
    payload: WorldBookUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[WorldBookDetailData]:
    """更新世界书名称、预算、递归配置与可见性 (仅所有者)。"""
    data = await WorldBookService.update_worldbook(
        db,
        worldbook_id=worldbook_id,
        owner_user_id=current_user.id,
        request=payload,
    )
    return ok(data=data, message="世界书更新成功", request_id=_request_id(request))


@router.delete(
    "/{worldbook_id}",
    response_model=ApiResponse[WorldBookDeleteData],
    summary="删除世界书",
)
async def delete_worldbook(
    request: Request,
    worldbook_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[WorldBookDeleteData]:
    """删除世界书并级联清理下属词条与自动机缓存 (仅所有者)。"""
    data = await WorldBookService.delete_worldbook(
        db,
        worldbook_id=worldbook_id,
        owner_user_id=current_user.id,
    )
    return ok(data=data, message="世界书已删除", request_id=_request_id(request))


@router.post(
    "/{worldbook_id}/entries",
    response_model=ApiResponse[WorldBookEntryData],
    summary="新增世界书词条",
)
async def create_worldbook_entry(
    request: Request,
    worldbook_id: uuid.UUID,
    payload: WorldBookEntryCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[WorldBookEntryData]:
    """新增词条, 自动计算正文 SHA-256 摘要、Token 估算并递增世界书版本号。"""
    data = await WorldBookService.create_entry(
        db,
        worldbook_id=worldbook_id,
        owner_user_id=current_user.id,
        request=payload,
    )
    return ok(data=data, message="词条创建成功", request_id=_request_id(request))


@router.put(
    "/{worldbook_id}/entries/{entry_id}",
    response_model=ApiResponse[WorldBookEntryData],
    summary="更新世界书词条",
)
async def update_worldbook_entry(
    request: Request,
    worldbook_id: uuid.UUID,
    entry_id: uuid.UUID,
    payload: WorldBookEntryUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[WorldBookEntryData]:
    """更新词条内容与触发条件; 正文变化时清空待重算向量并递增世界书版本号。"""
    data = await WorldBookService.update_entry(
        db,
        worldbook_id=worldbook_id,
        entry_id=entry_id,
        owner_user_id=current_user.id,
        request=payload,
    )
    return ok(data=data, message="词条更新成功", request_id=_request_id(request))


@router.delete(
    "/{worldbook_id}/entries/{entry_id}",
    response_model=ApiResponse[WorldBookDeleteData],
    summary="删除世界书词条",
)
async def delete_worldbook_entry(
    request: Request,
    worldbook_id: uuid.UUID,
    entry_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[WorldBookDeleteData]:
    """删除词条并递增世界书版本号使自动机缓存失效。"""
    data = await WorldBookService.delete_entry(
        db,
        worldbook_id=worldbook_id,
        entry_id=entry_id,
        owner_user_id=current_user.id,
    )
    return ok(data=data, message="词条已删除", request_id=_request_id(request))


@router.get(
    "/{worldbook_id}/export",
    response_model=ApiResponse[WorldBookExportData],
    summary="导出标准 SillyTavern WorldBook JSON",
)
async def export_worldbook(
    request: Request,
    worldbook_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    current_user: Annotated[User | None, Depends(get_optional_user)],
) -> ApiResponse[WorldBookExportData]:
    """导出标准 SillyTavern WorldBook JSON 数据 (私有世界书防越权)。"""
    data = await WorldBookService.export_sillytavern_worldbook(
        db,
        worldbook_id=worldbook_id,
        current_user_id=current_user.id if current_user is not None else None,
    )
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "/{worldbook_id}/test-recall",
    response_model=ApiResponse[WorldBookRecallResult],
    summary="调试世界书四步混合召回结果",
)
async def test_worldbook_recall(
    request: Request,
    worldbook_id: uuid.UUID,
    payload: WorldBookTestRecallRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[WorldBookRecallResult]:
    """传入样例对话文本与可选向量, 实时调试目标世界书的命中词条与降级状态。"""
    data = await WorldBookService.test_recall_worldbook(
        db,
        worldbook_id=worldbook_id,
        current_user_id=current_user.id,
        request=payload,
    )
    return ok(data=data, request_id=_request_id(request))


__all__ = ["router"]
