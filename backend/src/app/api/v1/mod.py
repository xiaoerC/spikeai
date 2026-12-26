"""C 端 Mod 广场、付费购买、激活鉴权与优先级矩阵 REST API 路由。

Usage:
    from app.api.v1.mod import router as mod_router
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.wallet import require_idempotency_key
from app.core.audit import extract_request_id
from app.core.database import get_async_db
from app.core.response import ApiResponse, PaginatedData, ok
from app.core.security import get_current_user, get_optional_user
from app.models.user import User
from app.schemas.mod import (
    ActiveModMatrixData,
    ModActivateRequest,
    ModCategory,
    ModCreateRequest,
    ModDeleteData,
    ModItemData,
    ModPurchaseData,
    ModReorderRequest,
    ModStatusUpdateRequest,
    ModUpdateRequest,
    UserActiveModItemData,
)
from app.services.mod_activation_service import ModActivationService
from app.services.mod_service import ModService

router = APIRouter(prefix="/mods", tags=["mods"])


def _request_id(request: Request) -> str | None:
    """提取请求链路追踪 ID, 空值归一为 None。"""
    rid = extract_request_id(request)
    return rid or None


@router.get(
    "",
    response_model=ApiResponse[PaginatedData[ModItemData]],
    summary="分页浏览 Mod 广场或本人创作列表",
)
async def list_mods(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    current_user: Annotated[User | None, Depends(get_optional_user)],
    category: Annotated[ModCategory | None, Query(description="按 Mod 分类筛选")] = None,
    keyword: Annotated[str | None, Query(max_length=120, description="名称或简介关键词")] = None,
    mine: Annotated[bool, Query(description="仅查看本人创作的 Mod (需登录)")] = False,
    page: Annotated[int, Query(ge=1, description="页码 (从 1 开始)")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="单页条数 (1-100)")] = 20,
) -> ApiResponse[PaginatedData[ModItemData]]:
    """返回 Mod 广场列表, 非本人仅可见 published 状态, 附带用户购买与激活态。"""
    data = await ModService.list_mods(
        db,
        current_user_id=current_user.id if current_user is not None else None,
        category=category,
        keyword=keyword,
        mine=mine,
        page=page,
        page_size=page_size,
    )
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "",
    response_model=ApiResponse[ModItemData],
    summary="创建叙事 Mod",
)
async def create_mod(
    request: Request,
    payload: ModCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[ModItemData]:
    """创建新的叙事 Mod 模组 (支持多锚点补丁、安全正则与默认变量)。"""
    data = await ModService.create_mod(
        db,
        creator_id=current_user.id,
        request=payload,
    )
    return ok(data=data, message="Mod 创建成功", request_id=_request_id(request))


@router.get(
    "/active/list",
    response_model=ApiResponse[ActiveModMatrixData],
    summary="获取当前用户激活 Mod 矩阵与聚合补丁摘要",
)
async def list_active_mods(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[ActiveModMatrixData]:
    """返回当前用户已装配 Mod 列表及按 priority_order 升序聚合的补丁摘要。"""
    data = await ModActivationService.get_active_matrix(db, user_id=current_user.id)
    return ok(data=data, request_id=_request_id(request))


@router.put(
    "/active/reorder",
    response_model=ApiResponse[ActiveModMatrixData],
    summary="批量更新激活 Mod 优先级与开关状态",
)
async def reorder_active_mods(
    request: Request,
    payload: ModReorderRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[ActiveModMatrixData]:
    """批量调整当前用户已装配 Mod 的 priority_order 与启用状态。"""
    data = await ModActivationService.reorder_active_mods(
        db,
        user_id=current_user.id,
        request=payload,
    )
    return ok(data=data, message="Mod 优先级矩阵更新成功", request_id=_request_id(request))


@router.get(
    "/{mod_id}",
    response_model=ApiResponse[ModItemData],
    summary="获取 Mod 详情",
)
async def get_mod_detail(
    request: Request,
    mod_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    current_user: Annotated[User | None, Depends(get_optional_user)],
) -> ApiResponse[ModItemData]:
    """返回 Mod 详情, 非公开状态仅创作者本人可查 (防 IDOR)。"""
    data = await ModService.get_mod_detail(
        db,
        mod_id=mod_id,
        current_user_id=current_user.id if current_user is not None else None,
    )
    return ok(data=data, request_id=_request_id(request))


@router.put(
    "/{mod_id}",
    response_model=ApiResponse[ModItemData],
    summary="更新 Mod 内容与配置",
)
async def update_mod(
    request: Request,
    mod_id: uuid.UUID,
    payload: ModUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[ModItemData]:
    """更新 Mod 元数据、定价、补丁与安全正则 (仅创作者)。"""
    data = await ModService.update_mod(
        db,
        mod_id=mod_id,
        creator_id=current_user.id,
        request=payload,
    )
    return ok(data=data, message="Mod 更新成功", request_id=_request_id(request))


@router.patch(
    "/{mod_id}/status",
    response_model=ApiResponse[ModItemData],
    summary="切换 Mod 发布状态",
)
async def update_mod_status(
    request: Request,
    mod_id: uuid.UUID,
    payload: ModStatusUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[ModItemData]:
    """切换 Mod 在 draft / published / private 之间的状态 (被封禁禁止自助发布)。"""
    data = await ModService.update_mod_status(
        db,
        mod_id=mod_id,
        creator_id=current_user.id,
        request=payload,
    )
    return ok(data=data, message="Mod 状态更新成功", request_id=_request_id(request))


@router.delete(
    "/{mod_id}",
    response_model=ApiResponse[ModDeleteData],
    summary="删除 Mod",
)
async def delete_mod(
    request: Request,
    mod_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[ModDeleteData]:
    """删除 Mod 模组 (仅创作者)。"""
    data = await ModService.delete_mod(
        db,
        mod_id=mod_id,
        creator_id=current_user.id,
    )
    return ok(data=data, message="Mod 已删除", request_id=_request_id(request))


@router.post(
    "/{mod_id}/purchase",
    response_model=ApiResponse[ModPurchaseData],
    summary="购买付费 Mod (强幂等 + 90/10 分成)",
)
async def purchase_mod(
    request: Request,
    mod_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
    idempotency_key: Annotated[str, Depends(require_idempotency_key)],
) -> ApiResponse[ModPurchaseData]:
    """购买 Mod: 强校验 Idempotency-Key, 升序双锁扣款 90/10 分成并写入购买凭证。"""
    data = await ModActivationService.purchase_mod(
        db,
        buyer_id=current_user.id,
        mod_id=mod_id,
        idempotency_key=idempotency_key,
    )
    return ok(data=data, message="Mod 购买成功", request_id=_request_id(request))


@router.post(
    "/{mod_id}/activate",
    response_model=ApiResponse[UserActiveModItemData],
    summary="启用或停用 Mod",
)
async def activate_mod(
    request: Request,
    mod_id: uuid.UUID,
    payload: ModActivateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[UserActiveModItemData]:
    """装配并启用/停用 Mod; 付费 Mod 强制校验购买凭证, 首次装配维护 install_count。"""
    data = await ModActivationService.activate_mod(
        db,
        user_id=current_user.id,
        mod_id=mod_id,
        request=payload,
    )
    return ok(data=data, message="Mod 激活状态已更新", request_id=_request_id(request))


__all__ = ["router"]
