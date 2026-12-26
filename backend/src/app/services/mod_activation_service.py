"""Mod 付费 90/10 升序行锁购买、激活权限校验、优先级矩阵与补丁聚合服务。

付费 Mod 购买强制按 ``sorted([buyer_id, creator_id])`` 升序施加 ``FOR UPDATE`` 行锁消除死锁,
强校验 ``Idempotency-Key`` 并与 ``UserModPurchase`` 凭证同事务原子落盘;
激活、重排与聚合时强校验付费凭证与非封禁状态, 阻断未购白嫖与违规模组注入。

Usage:
    from app.services.mod_activation_service import (
        ActiveModPatchSummary,
        ModActivationService,
        get_active_mod_patches,
    )
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Final, cast

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import (
    BadRequestException,
    ConflictException,
    ForbiddenException,
    InsufficientBalanceException,
    NotFoundException,
)
from app.models.mod import ModItem, UserActiveMod, UserModPurchase
from app.models.user import UserWallet, WalletTransaction
from app.schemas.mod import (
    SUPPORTED_MOD_ANCHORS,
    ActiveModMatrixData,
    ActiveModPatchSummary,
    ModActivateRequest,
    ModCategory,
    ModCurrency,
    ModPurchaseData,
    ModReorderRequest,
    ModStatus,
    UserActiveModItemData,
    parse_mod_patches,
    parse_mod_regex_rules,
)

MOD_CREATOR_SHARE_PERCENT: Final[int] = 90
_MIN_IDEM_LEN, _MAX_IDEM_LEN = 4, 112


def _normalize_idem_key(raw_key: str) -> str:
    """校验并规整幂等键, 为创作者分成流水派生键预留长度余量。"""
    key = raw_key.strip()
    valid_len = _MIN_IDEM_LEN <= len(key) <= _MAX_IDEM_LEN
    if not valid_len or not key.isascii() or not key.isprintable():
        raise BadRequestException(
            f"Idempotency-Key 需为 {_MIN_IDEM_LEN}-{_MAX_IDEM_LEN} 位可见 ASCII"
        )
    return key


def _split_revenue(gross: int) -> tuple[int, int]:
    """按 90% 创作者实得 / 10% 平台分成精确拆分整数金额。"""
    creator_net = (gross * MOD_CREATOR_SHARE_PERCENT) // 100
    return creator_net, gross - creator_net


def _wallet_balance(wallet: UserWallet, currency: ModCurrency) -> int:
    """读取钱包对应币种余额。"""
    return wallet.star_coins if currency == "star" else wallet.moon_gems


def _apply_delta(wallet: UserWallet, currency: ModCurrency, delta: int) -> int:
    """持锁变更余额并递增版本号, 严禁余额为负。"""
    current = _wallet_balance(wallet, currency)
    if (updated := current + delta) < 0:
        raise InsufficientBalanceException(
            "账户余额不足, 无法购买该付费 Mod",
            details={"currency": currency, "required": abs(delta), "available": current},
        )
    setattr(wallet, "star_coins" if currency == "star" else "moon_gems", updated)
    wallet.version += 1
    return updated


async def _lock_wallets_asc(
    db: AsyncSession, user_ids: list[uuid.UUID]
) -> dict[uuid.UUID, UserWallet]:
    """按 ``user_id`` 升序一次性加 ``FOR UPDATE`` 悲观行锁, 消除 AB-BA 死锁。"""
    stmt = (
        select(UserWallet)
        .where(UserWallet.user_id.in_(sorted(set(user_ids))))
        .order_by(UserWallet.user_id.asc())
        .with_for_update()
    )
    return {row.user_id: row for row in (await db.execute(stmt)).scalars().all()}


async def load_mod_by_id(db: AsyncSession, mod_id: uuid.UUID) -> ModItem:
    """按主键查询 Mod 实体, 不存在时抛出 404。"""
    stmt = select(ModItem).where(ModItem.id == mod_id)
    if (mod := (await db.execute(stmt)).scalar_one_or_none()) is None:
        raise NotFoundException("Mod 不存在", details={"mod_id": str(mod_id)})
    return mod


def _build_active_item(active_rec: UserActiveMod, mod: ModItem) -> UserActiveModItemData:
    """装配单条用户激活 Mod 矩阵项。"""
    return UserActiveModItemData(
        id=active_rec.id, mod_id=mod.id, mod_name=mod.name, mod_summary=mod.summary,
        mod_category=cast(ModCategory, mod.category), mod_status=cast(ModStatus, mod.status),
        mod_version=mod.version, price_currency=cast(ModCurrency, mod.price_currency),
        price_amount=mod.price_amount, priority_order=active_rec.priority_order,
        is_active=active_rec.is_active, config_json=dict(active_rec.config_json or {}),
        updated_at=active_rec.updated_at,
    )


async def assert_can_activate_mod(
    db: AsyncSession, *, user_id: uuid.UUID, mod: ModItem
) -> None:
    """校验激活与装配安全前提: 封禁、他人未公开与未购付费 Mod 均硬阻断。"""
    if mod.status == "banned":
        raise ForbiddenException("该 Mod 已被封禁, 禁止激活")
    if mod.creator_id != user_id and mod.status != "published":
        raise ForbiddenException("该 Mod 未公开发布, 禁止激活")
    if mod.creator_id != user_id and mod.price_amount > 0:
        stmt = select(UserModPurchase.id).where(
            UserModPurchase.user_id == user_id, UserModPurchase.mod_id == mod.id
        )
        if (await db.execute(stmt)).scalar_one_or_none() is None:
            raise ForbiddenException("请先购买该付费 Mod")


def _assemble_summary(
    rows: list[tuple[UserActiveMod, ModItem]], *, user_id: uuid.UUID, purchased_ids: set[uuid.UUID]
) -> ActiveModPatchSummary:
    """按 ``priority_order ASC`` 组装有效激活 Mod 的多锚点补丁、安全正则与默认变量。"""
    active_ids: list[str] = []
    by_anchor: dict[str, list[str]] = {a: [] for a in SUPPORTED_MOD_ANCHORS}
    regex_rules: list[dict[str, Any]] = []
    default_vars: dict[str, Any] = {}

    for rec, mod in rows:
        if not rec.is_active or mod.status == "banned":
            continue
        if mod.price_amount > 0 and mod.creator_id != user_id and mod.id not in purchased_ids:
            continue
        mod_id_str = str(mod.id)
        active_ids.append(mod_id_str)
        for patch in parse_mod_patches(mod.prompt_patches_json):
            if patch.enabled:
                by_anchor[patch.anchor].append(patch.content)
        for rule in parse_mod_regex_rules(mod.regex_rules_json):
            if rule.enabled:
                regex_rules.append({
                    "mod_id": mod_id_str, "name": rule.name, "pattern": rule.pattern,
                    "replacement": rule.replacement, "scope": rule.scope,
                    "flags": rule.flags, "enabled": True,
                })
        if isinstance(mod.default_variables_json, dict):
            default_vars.update(mod.default_variables_json)
        if isinstance(rec.config_json, dict):
            default_vars.update(rec.config_json)

    return ActiveModPatchSummary(
        active_mod_ids=active_ids,
        patches_by_anchor={k: v for k, v in by_anchor.items() if v},
        regex_rules=regex_rules,
        default_variables=default_vars,
    )


async def _fetch_active_rows(
    db: AsyncSession, user_id: uuid.UUID, *, only_active: bool = False
) -> tuple[list[tuple[UserActiveMod, ModItem]], set[uuid.UUID]]:
    """查询用户装配矩阵行并批量校验付费购买凭证。"""
    filters: list[Any] = [UserActiveMod.user_id == user_id]
    if only_active:
        filters.extend([UserActiveMod.is_active.is_(True), ModItem.status != "banned"])
    stmt = (
        select(UserActiveMod, ModItem)
        .join(ModItem, ModItem.id == UserActiveMod.mod_id)
        .where(*filters)
        .order_by(
            UserActiveMod.priority_order.asc(),
            UserActiveMod.created_at.asc(),
            UserActiveMod.id.asc(),
        )
    )
    raw_rows = (await db.execute(stmt)).all()
    rows = [(cast(UserActiveMod, r[0]), cast(ModItem, r[1])) for r in raw_rows]
    paid_ids = [m.id for _, m in rows if m.price_amount > 0 and m.creator_id != user_id]
    if not paid_ids:
        return rows, set()
    p_stmt = select(UserModPurchase.mod_id).where(
        UserModPurchase.user_id == user_id, UserModPurchase.mod_id.in_(paid_ids)
    )
    return rows, set((await db.execute(p_stmt)).scalars().all())


async def _build_idem_purchase_replay(
    db: AsyncSession, existing_tx: WalletTransaction, *, buyer_id: uuid.UUID, mod: ModItem
) -> ModPurchaseData:
    """校验并重建同 ``Idempotency-Key`` 付费购买幂等重放响应。"""
    if existing_tx.user_id != buyer_id:
        raise ConflictException("该 Idempotency-Key 已被其他用户占用")
    if existing_tx.tx_type != "mod_purchase":
        raise ConflictException("该 Idempotency-Key 已绑定其他流水类型")
    if existing_tx.reference_id != str(mod.id):
        raise ConflictException("该 Idempotency-Key 已用于购买其他 Mod")
    p_stmt = select(UserModPurchase).where(
        UserModPurchase.user_id == buyer_id, UserModPurchase.mod_id == mod.id
    )
    existing_p = (await db.execute(p_stmt)).scalar_one_or_none()
    gross = abs(existing_tx.amount)
    def_net, def_fee = _split_revenue(gross)
    meta = existing_tx.metadata_json or {}
    raw_c_tx = meta.get("creator_tx_id")
    creator_tx_id = uuid.UUID(raw_c_tx) if isinstance(raw_c_tx, str) and raw_c_tx else None
    return ModPurchaseData(
        mod_id=mod.id, purchase_id=existing_p.id if existing_p else None,
        transaction_id=existing_tx.id, creator_transaction_id=creator_tx_id,
        currency=cast(ModCurrency, existing_tx.currency), amount_paid=gross,
        creator_net_amount=int(meta.get("creator_net_amount", def_net)),
        platform_fee=int(meta.get("platform_fee", def_fee)),
        buyer_balance_after=existing_tx.balance_after, already_owned=True,
    )


async def _record_purchase_ledger(
    db: AsyncSession, *, buyer_id: uuid.UUID, mod: ModItem, currency: ModCurrency,
    buyer_w: UserWallet, creator_w: UserWallet, idem_key: str, commit: bool,
) -> ModPurchaseData:
    """在已持双锁状态下执行 90/10 扣款入账、写双边不可变流水并落盘凭证。"""
    gross = mod.price_amount
    creator_net, platform_fee = _split_revenue(gross)
    buyer_after = _apply_delta(buyer_w, currency, -gross)
    creator_after = (
        _apply_delta(creator_w, currency, creator_net)
        if creator_net > 0
        else _wallet_balance(creator_w, currency)
    )
    now = datetime.now(UTC)
    b_tx_id, c_tx_id = uuid.uuid4(), (uuid.uuid4() if creator_net > 0 else None)
    meta: dict[str, Any] = {
        "mod_id": str(mod.id), "mod_name": mod.name, "gross_amount": gross,
        "creator_net_amount": creator_net, "platform_fee": platform_fee,
        "creator_tx_id": str(c_tx_id) if c_tx_id else "",
    }
    db.add(WalletTransaction(
        id=b_tx_id, user_id=buyer_id, tx_type="mod_purchase", currency=currency,
        amount=-gross, balance_after=buyer_after, idempotency_key=idem_key,
        counterparty_user_id=mod.creator_id, reference_type="mod", reference_id=str(mod.id),
        description=f"购买付费 Mod: {mod.name}", metadata_json=meta, created_at=now,
    ))
    if c_tx_id is not None:
        db.add(WalletTransaction(
            id=c_tx_id, user_id=mod.creator_id, tx_type="mod_sale", currency=currency,
            amount=creator_net, balance_after=creator_after,
            idempotency_key=f"{idem_key}:creator", related_tx_id=b_tx_id,
            counterparty_user_id=buyer_id, reference_type="mod", reference_id=str(mod.id),
            description=f"Mod 售出分成 (90%): {mod.name}", metadata_json=meta, created_at=now,
        ))
    purchase = UserModPurchase(
        id=uuid.uuid4(), user_id=buyer_id, mod_id=mod.id, currency=currency,
        amount_paid=gross, transaction_id=b_tx_id, created_at=now,
    )
    db.add(purchase)
    try:
        await db.flush()
        if commit:
            await db.commit()
    except IntegrityError as exc:
        raise ConflictException("Mod 购买并发或幂等键冲突, 请刷新后重试") from exc
    return ModPurchaseData(
        mod_id=mod.id, purchase_id=purchase.id, transaction_id=b_tx_id,
        creator_transaction_id=c_tx_id, currency=currency, amount_paid=gross,
        creator_net_amount=creator_net, platform_fee=platform_fee,
        buyer_balance_after=buyer_after, already_owned=False,
    )


async def get_active_mod_patches(db: AsyncSession, user_id: uuid.UUID) -> ActiveModPatchSummary:
    """汇总当前用户全部有效激活 Mod 的多锚点补丁、安全正则与默认变量。"""
    rows, purchased_ids = await _fetch_active_rows(db, user_id, only_active=True)
    return _assemble_summary(rows, user_id=user_id, purchased_ids=purchased_ids)


class ModActivationService:
    """付费 Mod 购买、激活权限校验与用户优先级矩阵领域服务。"""

    @staticmethod
    async def purchase_mod(
        db: AsyncSession, *, buyer_id: uuid.UUID, mod_id: uuid.UUID,
        idempotency_key: str, commit: bool = True,
    ) -> ModPurchaseData:
        """购买付费 Mod: 升序锁双钱包防死锁, 90/10 分成记双边流水并落盘凭证。"""
        idem_key = _normalize_idem_key(idempotency_key)
        mod = await load_mod_by_id(db, mod_id)
        if mod.status == "banned":
            raise ForbiddenException("该 Mod 已被封禁, 无法购买")
        if mod.creator_id != buyer_id and mod.status != "published":
            raise ForbiddenException("该 Mod 未公开发布, 无法购买")

        currency = cast(ModCurrency, mod.price_currency)
        if mod.creator_id == buyer_id or mod.price_amount == 0:
            w_stmt = select(UserWallet).where(UserWallet.user_id == buyer_id)
            wallet = (await db.execute(w_stmt)).scalar_one_or_none()
            bal = _wallet_balance(wallet, currency) if wallet is not None else 0
            return ModPurchaseData(
                mod_id=mod.id, currency=currency, amount_paid=0, creator_net_amount=0,
                platform_fee=0, buyer_balance_after=bal, already_owned=True,
            )

        wallets = await _lock_wallets_asc(db, [buyer_id, mod.creator_id])
        tx_stmt = select(WalletTransaction).where(WalletTransaction.idempotency_key == idem_key)
        if (existing_tx := (await db.execute(tx_stmt)).scalar_one_or_none()) is not None:
            return await _build_idem_purchase_replay(db, existing_tx, buyer_id=buyer_id, mod=mod)

        p_stmt = select(UserModPurchase).where(
            UserModPurchase.user_id == buyer_id, UserModPurchase.mod_id == mod.id
        )
        if (owned := (await db.execute(p_stmt)).scalar_one_or_none()) is not None:
            c_net, p_fee = _split_revenue(owned.amount_paid)
            bw = wallets.get(buyer_id)
            return ModPurchaseData(
                mod_id=mod.id, purchase_id=owned.id, transaction_id=owned.transaction_id,
                currency=cast(ModCurrency, owned.currency), amount_paid=owned.amount_paid,
                creator_net_amount=c_net, platform_fee=p_fee,
                buyer_balance_after=_wallet_balance(bw, currency) if bw else 0, already_owned=True,
            )

        buyer_w, creator_w = wallets.get(buyer_id), wallets.get(mod.creator_id)
        if buyer_w is None or creator_w is None:
            missing = buyer_id if buyer_w is None else mod.creator_id
            raise NotFoundException(
                "买家钱包不存在" if buyer_w is None else "创作者钱包不存在",
                details={"user_id": str(missing)},
            )
        return await _record_purchase_ledger(
            db, buyer_id=buyer_id, mod=mod, currency=currency,
            buyer_w=buyer_w, creator_w=creator_w, idem_key=idem_key, commit=commit,
        )

    @staticmethod
    async def get_active_matrix(db: AsyncSession, *, user_id: uuid.UUID) -> ActiveModMatrixData:
        """返回当前用户的激活 Mod 优先级矩阵列表与聚合补丁摘要。"""
        rows, purchased_ids = await _fetch_active_rows(db, user_id, only_active=False)
        return ActiveModMatrixData(
            items=[_build_active_item(rec, mod) for rec, mod in rows],
            patch_summary=_assemble_summary(rows, user_id=user_id, purchased_ids=purchased_ids),
        )

    @staticmethod
    async def activate_mod(
        db: AsyncSession, *, user_id: uuid.UUID, mod_id: uuid.UUID,
        request: ModActivateRequest, commit: bool = True,
    ) -> UserActiveModItemData:
        """启用或停用 Mod; 付费 Mod 强校验购买凭证, 首次装配维护 install_count。"""
        stmt = select(ModItem).where(ModItem.id == mod_id).with_for_update()
        if (mod := (await db.execute(stmt)).scalar_one_or_none()) is None:
            raise NotFoundException("Mod 不存在", details={"mod_id": str(mod_id)})
        act_stmt = select(UserActiveMod).where(
            UserActiveMod.user_id == user_id, UserActiveMod.mod_id == mod.id
        )
        active_rec = (await db.execute(act_stmt)).scalar_one_or_none()
        if request.is_active or active_rec is None:
            await assert_can_activate_mod(db, user_id=user_id, mod=mod)

        now = datetime.now(UTC)
        if active_rec is None:
            prio = request.priority_order if request.priority_order is not None else 100
            active_rec = UserActiveMod(
                id=uuid.uuid4(), user_id=user_id, mod_id=mod.id, priority_order=prio,
                is_active=request.is_active, config_json=dict(request.config_json or {}),
                created_at=now, updated_at=now,
            )
            mod.install_count += 1
            mod.updated_at = now
            db.add(active_rec)
        else:
            active_rec.is_active = request.is_active
            if request.priority_order is not None:
                active_rec.priority_order = request.priority_order
            if request.config_json is not None:
                active_rec.config_json = dict(request.config_json)
            active_rec.updated_at = now
        await db.flush()
        if commit:
            await db.commit()
        return _build_active_item(active_rec, mod)

    @staticmethod
    async def reorder_active_mods(
        db: AsyncSession, *, user_id: uuid.UUID,
        request: ModReorderRequest, commit: bool = True,
    ) -> ActiveModMatrixData:
        """批量更新当前用户激活 Mod 的 ``priority_order`` 与开关状态。"""
        seen: set[uuid.UUID] = set()
        for item in request.items:
            if item.mod_id in seen:
                raise BadRequestException("排序列表中存在重复的 Mod ID")
            seen.add(item.mod_id)

        rows, _ = await _fetch_active_rows(db, user_id, only_active=False)
        by_mod = {mod.id: (rec, mod) for rec, mod in rows}
        now = datetime.now(UTC)
        for item in request.items:
            if (pair := by_mod.get(item.mod_id)) is None:
                raise NotFoundException(
                    "排序列表包含未装配的 Mod", details={"mod_id": str(item.mod_id)}
                )
            rec, mod = pair
            if item.is_active is True:
                await assert_can_activate_mod(db, user_id=user_id, mod=mod)
            rec.priority_order = item.priority_order
            if item.is_active is not None:
                rec.is_active = item.is_active
            rec.updated_at = now
        await db.flush()
        if commit:
            await db.commit()
        return await ModActivationService.get_active_matrix(db, user_id=user_id)


__all__ = [
    "MOD_CREATOR_SHARE_PERCENT",
    "ActiveModPatchSummary",
    "ModActivationService",
    "assert_can_activate_mod",
    "get_active_mod_patches",
    "load_mod_by_id",
]
