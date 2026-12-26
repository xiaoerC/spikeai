"""Mod 广场 CRUD 与跨切片契约导出服务。

负责 Mod 浏览、详情脱敏、创作者生命周期管理; 付费购买、激活权限校验、优先级重排与
补丁聚合能力由 ``mod_activation_service`` 承载并在本模块统一 re-export。

Usage:
    from app.services.mod_service import (
        ActiveModPatchSummary,
        ModService,
        get_active_mod_patches,
    )
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Final, cast

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenException, UnauthorizedException
from app.core.response import PaginatedData
from app.models.mod import ModItem, UserActiveMod, UserModPurchase
from app.schemas.mod import (
    ActiveModMatrixData,
    ActiveModPatchSummary,
    ModActivateRequest,
    ModCategory,
    ModCreateRequest,
    ModCurrency,
    ModDeleteData,
    ModItemData,
    ModPurchaseData,
    ModReorderRequest,
    ModStatus,
    ModStatusUpdateRequest,
    ModUpdateRequest,
    UserActiveModItemData,
    parse_mod_patches,
    parse_mod_regex_rules,
)
from app.services.mod_activation_service import (
    MOD_CREATOR_SHARE_PERCENT,
    ModActivationService,
    get_active_mod_patches,
    load_mod_by_id,
)

_MOD_SIMPLE_FIELDS: Final[tuple[str, ...]] = (
    "name",
    "summary",
    "description",
    "category",
    "icon_url",
    "price_currency",
    "price_amount",
    "version",
)


def _build_mod_data(
    mod: ModItem,
    *,
    current_user_id: uuid.UUID | None,
    purchased_ids: set[uuid.UUID],
    active_map: dict[uuid.UUID, UserActiveMod],
) -> ModItemData:
    """装配含用户购买/激活态与未购付费源码保护的 Mod 响应模型。"""
    is_creator = current_user_id is not None and mod.creator_id == current_user_id
    expose = mod.price_amount == 0 or is_creator or (mod.id in purchased_ids)
    active_rec = active_map.get(mod.id)
    patches = parse_mod_patches(mod.prompt_patches_json)
    regex_rules = parse_mod_regex_rules(mod.regex_rules_json)
    return ModItemData(
        id=mod.id,
        creator_id=mod.creator_id,
        name=mod.name,
        summary=mod.summary,
        description=mod.description,
        category=cast(ModCategory, mod.category),
        icon_url=mod.icon_url,
        price_currency=cast(ModCurrency, mod.price_currency),
        price_amount=mod.price_amount,
        prompt_patch_count=len(patches),
        prompt_patches=patches if expose else [],
        regex_rules=regex_rules if expose else [],
        default_variables=dict(mod.default_variables_json or {}) if expose else {},
        version=mod.version,
        status=cast(ModStatus, mod.status),
        install_count=mod.install_count,
        is_purchased=(current_user_id is not None and expose),
        is_active=bool(active_rec.is_active) if active_rec is not None else False,
        priority_order=active_rec.priority_order if active_rec is not None else None,
        created_at=mod.created_at,
        updated_at=mod.updated_at,
    )


async def _load_owned_mod(
    db: AsyncSession, mod_id: uuid.UUID, creator_id: uuid.UUID, *, allow_banned: bool = False
) -> ModItem:
    """校验 Mod 存在、归属创作者且可选校验未被管理员封禁。"""
    mod = await load_mod_by_id(db, mod_id)
    if mod.creator_id != creator_id:
        raise ForbiddenException("仅 Mod 创作者可执行此操作")
    if not allow_banned and mod.status == "banned":
        raise ForbiddenException("该 Mod 已被管理员封禁, 禁止变更或自助发布")
    return mod


async def _load_user_mod_states(
    db: AsyncSession, user_id: uuid.UUID | None, mod_ids: list[uuid.UUID]
) -> tuple[set[uuid.UUID], dict[uuid.UUID, UserActiveMod]]:
    """批量加载当前用户对目标 Mod 集合的购买凭证与激活记录。"""
    if user_id is None or not mod_ids:
        return set(), {}
    p_stmt = select(UserModPurchase.mod_id).where(
        UserModPurchase.user_id == user_id, UserModPurchase.mod_id.in_(mod_ids)
    )
    a_stmt = select(UserActiveMod).where(
        UserActiveMod.user_id == user_id, UserActiveMod.mod_id.in_(mod_ids)
    )
    purchased = set((await db.execute(p_stmt)).scalars().all())
    active_map = {rec.mod_id: rec for rec in (await db.execute(a_stmt)).scalars().all()}
    return purchased, active_map


class ModService:
    """Mod 广场 CRUD 领域服务 (激活与购买能力委托至 ``ModActivationService``)。"""

    @staticmethod
    async def list_mods(
        db: AsyncSession,
        *,
        current_user_id: uuid.UUID | None,
        category: ModCategory | None = None,
        keyword: str | None = None,
        mine: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedData[ModItemData]:
        """分页浏览 Mod 广场或本人创作列表, 附带当前用户购买与激活态。"""
        filters: list[Any] = []
        if mine:
            if current_user_id is None:
                raise UnauthorizedException("查询本人创作的 Mod 需要登录")
            filters.append(ModItem.creator_id == current_user_id)
        else:
            filters.append(ModItem.status == "published")
        if category is not None:
            filters.append(ModItem.category == category)
        if keyword and keyword.strip():
            like = f"%{keyword.strip()}%"
            filters.append(
                or_(
                    ModItem.name.ilike(like),
                    ModItem.summary.ilike(like),
                    ModItem.description.ilike(like),
                )
            )
        total = int(
            (await db.execute(select(func.count(ModItem.id)).where(*filters))).scalar_one() or 0
        )
        stmt = (
            select(ModItem)
            .where(*filters)
            .order_by(ModItem.install_count.desc(), ModItem.updated_at.desc(), ModItem.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        mods = list((await db.execute(stmt)).scalars().all())
        purchased_ids, active_map = await _load_user_mod_states(
            db, current_user_id, [m.id for m in mods]
        )
        items = [
            _build_mod_data(
                m,
                current_user_id=current_user_id,
                purchased_ids=purchased_ids,
                active_map=active_map,
            )
            for m in mods
        ]
        return PaginatedData[ModItemData](
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            has_more=(page * page_size) < total,
        )

    @staticmethod
    async def get_mod_detail(
        db: AsyncSession, *, mod_id: uuid.UUID, current_user_id: uuid.UUID | None
    ) -> ModItemData:
        """获取 Mod 详情, 非公开状态仅创作者本人可查 (防 IDOR)。"""
        mod = await load_mod_by_id(db, mod_id)
        if mod.status != "published" and mod.creator_id != current_user_id:
            raise ForbiddenException("无权访问该未公开 Mod")
        purchased_ids, active_map = await _load_user_mod_states(db, current_user_id, [mod.id])
        return _build_mod_data(
            mod,
            current_user_id=current_user_id,
            purchased_ids=purchased_ids,
            active_map=active_map,
        )

    @staticmethod
    async def create_mod(
        db: AsyncSession, *, creator_id: uuid.UUID, request: ModCreateRequest, commit: bool = True
    ) -> ModItemData:
        """创建叙事 Mod。"""
        now = datetime.now(UTC)
        mod = ModItem(
            id=uuid.uuid4(),
            creator_id=creator_id,
            name=request.name,
            summary=request.summary,
            description=request.description,
            category=request.category,
            icon_url=request.icon_url,
            price_currency=request.price_currency,
            price_amount=request.price_amount,
            prompt_patches_json=[p.model_dump() for p in request.prompt_patches],
            regex_rules_json=[r.model_dump() for r in request.regex_rules],
            default_variables_json=dict(request.default_variables),
            version=request.version,
            status=request.status,
            install_count=0,
            created_at=now,
            updated_at=now,
        )
        db.add(mod)
        await db.flush()
        if commit:
            await db.commit()
        return _build_mod_data(mod, current_user_id=creator_id, purchased_ids=set(), active_map={})

    @staticmethod
    async def update_mod(
        db: AsyncSession,
        *,
        mod_id: uuid.UUID,
        creator_id: uuid.UUID,
        request: ModUpdateRequest,
        commit: bool = True,
    ) -> ModItemData:
        """修改 Mod 内容与定价配置 (仅创作者且未被封禁)。"""
        mod = await _load_owned_mod(db, mod_id, creator_id, allow_banned=False)
        for field_name in _MOD_SIMPLE_FIELDS:
            if (val := getattr(request, field_name)) is not None:
                setattr(mod, field_name, val)
        if request.prompt_patches is not None:
            mod.prompt_patches_json = [p.model_dump() for p in request.prompt_patches]
        if request.regex_rules is not None:
            mod.regex_rules_json = [r.model_dump() for r in request.regex_rules]
        if request.default_variables is not None:
            mod.default_variables_json = dict(request.default_variables)
        mod.updated_at = datetime.now(UTC)
        await db.flush()
        if commit:
            await db.commit()
        return await ModService.get_mod_detail(db, mod_id=mod.id, current_user_id=creator_id)

    @staticmethod
    async def update_mod_status(
        db: AsyncSession,
        *,
        mod_id: uuid.UUID,
        creator_id: uuid.UUID,
        request: ModStatusUpdateRequest,
        commit: bool = True,
    ) -> ModItemData:
        """切换 Mod 发布状态 (仅创作者; 被管理员封禁后禁止自助发布)。"""
        mod = await _load_owned_mod(db, mod_id, creator_id, allow_banned=False)
        mod.status = request.status
        mod.updated_at = datetime.now(UTC)
        await db.flush()
        if commit:
            await db.commit()
        return await ModService.get_mod_detail(db, mod_id=mod.id, current_user_id=creator_id)

    @staticmethod
    async def delete_mod(
        db: AsyncSession, *, mod_id: uuid.UUID, creator_id: uuid.UUID, commit: bool = True
    ) -> ModDeleteData:
        """删除 Mod (仅创作者)。"""
        mod = await _load_owned_mod(db, mod_id, creator_id, allow_banned=True)
        await db.delete(mod)
        await db.flush()
        if commit:
            await db.commit()
        return ModDeleteData(deleted_id=mod_id)

    @staticmethod
    async def purchase_mod(
        db: AsyncSession,
        *,
        buyer_id: uuid.UUID,
        mod_id: uuid.UUID,
        idempotency_key: str,
        commit: bool = True,
    ) -> ModPurchaseData:
        """购买付费 Mod (委托至 ``ModActivationService``)。"""
        return await ModActivationService.purchase_mod(
            db,
            buyer_id=buyer_id,
            mod_id=mod_id,
            idempotency_key=idempotency_key,
            commit=commit,
        )

    @staticmethod
    async def get_active_matrix(db: AsyncSession, *, user_id: uuid.UUID) -> ActiveModMatrixData:
        """获取当前用户激活 Mod 优先级矩阵 (委托至 ``ModActivationService``)。"""
        return await ModActivationService.get_active_matrix(db, user_id=user_id)

    @staticmethod
    async def activate_mod(
        db: AsyncSession,
        *,
        user_id: uuid.UUID,
        mod_id: uuid.UUID,
        request: ModActivateRequest,
        commit: bool = True,
    ) -> UserActiveModItemData:
        """启用或停用 Mod (委托至 ``ModActivationService``)。"""
        return await ModActivationService.activate_mod(
            db,
            user_id=user_id,
            mod_id=mod_id,
            request=request,
            commit=commit,
        )

    @staticmethod
    async def reorder_active_mods(
        db: AsyncSession,
        *,
        user_id: uuid.UUID,
        request: ModReorderRequest,
        commit: bool = True,
    ) -> ActiveModMatrixData:
        """批量更新激活 Mod 优先级 (委托至 ``ModActivationService``)。"""
        return await ModActivationService.reorder_active_mods(
            db,
            user_id=user_id,
            request=request,
            commit=commit,
        )


__all__ = [
    "MOD_CREATOR_SHARE_PERCENT",
    "ActiveModPatchSummary",
    "ModActivationService",
    "ModService",
    "get_active_mod_patches",
]
