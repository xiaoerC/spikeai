"""管理后台财务治理、流水检索、强幂等调账与防重复冲正服务。

严格落实 CSO 资金不变量:
- 全部后台调账与冲正写请求强制校验 ``Idempotency-Key``;
- 对目标 ``UserWallet`` 施加 ``SELECT ... FOR UPDATE`` 悲观行锁并校验变动后余额非负;
- 反向冲正由业务预检与数据库唯一部分索引 ``uq_wallet_tx_refund_once`` 双重防重;
- 不可变流水账本仅执行追加写入, 且同事务写入 ``audit_logs``。

Usage:
    from app.services.admin_finance_service import (
        adjust_user_wallet,
        list_finance_transactions,
        refund_wallet_transaction,
    )
"""

from __future__ import annotations

import uuid
from typing import Final, Literal, cast

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_log
from app.core.errors import (
    BadRequestException,
    ConflictException,
    InsufficientBalanceException,
    NotFoundException,
)
from app.core.response import PaginatedData
from app.models.admin import AdminUser
from app.models.user import User, UserProfile, UserWallet, WalletTransaction
from app.schemas.admin_finance import (
    AdminFinanceAdjustRequest,
    AdminFinanceMutationOut,
    AdminFinanceRefundRequest,
    AdminWalletTransactionOut,
)

_MIN_IDEMPOTENCY_KEY_LEN: Final[int] = 4
_MAX_IDEMPOTENCY_KEY_LEN: Final[int] = 128


def _normalize_idempotency_key(raw_key: str | None) -> str:
    """校验并规整必填 ``Idempotency-Key`` 请求头。"""
    if raw_key is None:
        raise BadRequestException("缺少必填请求头 Idempotency-Key")
    cleaned = raw_key.strip()
    if len(cleaned) < _MIN_IDEMPOTENCY_KEY_LEN or len(cleaned) > _MAX_IDEMPOTENCY_KEY_LEN:
        raise BadRequestException(
            f"Idempotency-Key 长度须在 {_MIN_IDEMPOTENCY_KEY_LEN} 至 "
            f"{_MAX_IDEMPOTENCY_KEY_LEN} 字符之间",
        )
    if not cleaned.isascii() or not cleaned.isprintable():
        raise BadRequestException("Idempotency-Key 仅允许可见 ASCII 字符")
    return cleaned


def _as_currency(raw: str) -> Literal["star", "moon"]:
    """收窄数据库币种字面量类型以通过强类型校验。"""
    if raw not in ("star", "moon"):
        raise BadRequestException("不支持的币种类型", details={"currency": raw})
    return cast(Literal["star", "moon"], raw)


def _to_tx_out(
    tx: WalletTransaction,
    *,
    user_email: str | None = None,
    username: str | None = None,
) -> AdminWalletTransactionOut:
    """将流水 ORM 实体与可选用户快照组装为后台流水输出模型。"""
    return AdminWalletTransactionOut(
        id=tx.id,
        user_id=tx.user_id,
        user_email=user_email,
        username=username,
        tx_type=tx.tx_type,
        currency=_as_currency(tx.currency),
        amount=tx.amount,
        balance_after=tx.balance_after,
        idempotency_key=tx.idempotency_key,
        related_tx_id=tx.related_tx_id,
        counterparty_user_id=tx.counterparty_user_id,
        reference_type=tx.reference_type or "",
        reference_id=tx.reference_id or "",
        description=tx.description or "",
        metadata_json=dict(tx.metadata_json or {}),
        created_at=tx.created_at,
    )


def _apply_locked_wallet_delta(
    wallet: UserWallet,
    currency: Literal["star", "moon"],
    delta: int,
) -> int:
    """在持行锁状态下更新钱包余额与版本号, 余额严禁为负。"""
    current = wallet.star_coins if currency == "star" else wallet.moon_gems
    updated = current + delta
    if updated < 0:
        raise InsufficientBalanceException(
            "操作后用户余额将小于 0, 已拦截",
            details={
                "currency": currency,
                "available": current,
                "delta": delta,
            },
        )
    if currency == "star":
        wallet.star_coins = updated
    else:
        wallet.moon_gems = updated
    wallet.version += 1
    return updated


async def list_finance_transactions(
    db: AsyncSession,
    *,
    user_id: uuid.UUID | None = None,
    tx_type: str | None = None,
    currency: Literal["star", "moon"] | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedData[AdminWalletTransactionOut]:
    """分页查询全站资金流水账本 (单次 JOIN 消除 N+1)。"""
    filters = []
    if user_id is not None:
        filters.append(WalletTransaction.user_id == user_id)
    if tx_type and tx_type.strip():
        filters.append(WalletTransaction.tx_type == tx_type.strip())
    if currency is not None:
        filters.append(WalletTransaction.currency == currency)

    count_stmt = select(func.count(WalletTransaction.id)).where(*filters)
    total = int((await db.execute(count_stmt)).scalar_one() or 0)

    offset = (page - 1) * page_size
    rows_stmt = (
        select(WalletTransaction, User.email, UserProfile.username)
        .outerjoin(User, User.id == WalletTransaction.user_id)
        .outerjoin(UserProfile, UserProfile.user_id == WalletTransaction.user_id)
        .where(*filters)
        .order_by(WalletTransaction.created_at.desc(), WalletTransaction.id.desc())
        .offset(offset)
        .limit(page_size)
    )
    rows = (await db.execute(rows_stmt)).all()
    items = [
        _to_tx_out(tx, user_email=email, username=username)
        for tx, email, username in rows
    ]
    return PaginatedData[AdminWalletTransactionOut](
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        has_more=(offset + len(items)) < total,
    )


async def adjust_user_wallet(
    db: AsyncSession,
    *,
    operator: AdminUser,
    payload: AdminFinanceAdjustRequest,
    idempotency_key: str | None,
    request: Request | None = None,
    commit: bool = True,
) -> AdminFinanceMutationOut:
    """后台人工调账: 校验幂等键 -> FOR UPDATE 锁钱包 -> 校验非负 -> 追加流水与审计。"""
    idem_key = _normalize_idempotency_key(idempotency_key)
    if payload.amount == 0:
        raise BadRequestException("调账金额不能为 0")

    wallet_stmt = (
        select(UserWallet)
        .where(UserWallet.user_id == payload.user_id)
        .with_for_update()
    )
    wallet = (await db.execute(wallet_stmt)).scalar_one_or_none()
    if wallet is None:
        raise NotFoundException("目标用户钱包不存在", details={"user_id": str(payload.user_id)})

    existing_tx = (
        await db.execute(
            select(WalletTransaction).where(WalletTransaction.idempotency_key == idem_key)
        )
    ).scalar_one_or_none()
    if existing_tx is not None:
        if (
            existing_tx.tx_type != "admin_adjust"
            or existing_tx.user_id != payload.user_id
            or existing_tx.currency != payload.currency
            or existing_tx.amount != payload.amount
        ):
            raise ConflictException(
                "Idempotency-Key 已被其他业务或不同调账参数占用",
                details={"idempotency_key": idem_key},
            )
        return AdminFinanceMutationOut(
            transaction=_to_tx_out(existing_tx),
            star_coins=wallet.star_coins,
            moon_gems=wallet.moon_gems,
            wallet_version=wallet.version,
            idempotent_replay=True,
        )

    balance_after = _apply_locked_wallet_delta(wallet, payload.currency, payload.amount)
    tx = WalletTransaction(
        id=uuid.uuid4(),
        user_id=payload.user_id,
        tx_type="admin_adjust",
        currency=payload.currency,
        amount=payload.amount,
        balance_after=balance_after,
        idempotency_key=idem_key,
        reference_type="admin_op",
        reference_id=str(operator.id),
        description=payload.reason,
        metadata_json={
            "operator_id": str(operator.id),
            "operator_username": operator.username,
            "reason": payload.reason,
        },
    )
    db.add(tx)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictException(
            "调账幂等键冲突, 请勿重复提交",
            details={"idempotency_key": idem_key},
        ) from exc

    await record_audit_log(
        db,
        actor_type="admin",
        actor_id=operator.id,
        actor_name=operator.username,
        action="admin:finance:adjust",
        resource_type="user_wallet",
        resource_id=str(payload.user_id),
        status="success",
        detail={
            "tx_id": str(tx.id),
            "currency": payload.currency,
            "amount": payload.amount,
            "balance_after": balance_after,
            "idempotency_key": idem_key,
            "reason": payload.reason,
        },
        request=request,
    )
    if commit:
        await db.commit()

    return AdminFinanceMutationOut(
        transaction=_to_tx_out(tx),
        star_coins=wallet.star_coins,
        moon_gems=wallet.moon_gems,
        wallet_version=wallet.version,
        idempotent_replay=False,
    )


async def refund_wallet_transaction(
    db: AsyncSession,
    *,
    operator: AdminUser,
    payload: AdminFinanceRefundRequest,
    idempotency_key: str | None,
    request: Request | None = None,
    commit: bool = True,
) -> AdminFinanceMutationOut:
    """后台反向冲正: 校验幂等键与原单 -> 行锁钱包 -> 业务与 uq_wallet_tx_refund_once 双重防重。"""
    idem_key = _normalize_idempotency_key(idempotency_key)

    original_tx = (
        await db.execute(
            select(WalletTransaction).where(WalletTransaction.id == payload.target_tx_id)
        )
    ).scalar_one_or_none()
    if original_tx is None:
        raise NotFoundException(
            "待冲正的原资金流水不存在",
            details={"target_tx_id": str(payload.target_tx_id)},
        )
    if original_tx.tx_type == "admin_refund":
        raise BadRequestException(
            "禁止对冲正流水再次执行反向冲正",
            details={"target_tx_id": str(original_tx.id)},
        )

    wallet_stmt = (
        select(UserWallet)
        .where(UserWallet.user_id == original_tx.user_id)
        .with_for_update()
    )
    wallet = (await db.execute(wallet_stmt)).scalar_one_or_none()
    if wallet is None:
        raise NotFoundException(
            "目标用户钱包不存在",
            details={"user_id": str(original_tx.user_id)},
        )

    existing_idem_tx = (
        await db.execute(
            select(WalletTransaction).where(WalletTransaction.idempotency_key == idem_key)
        )
    ).scalar_one_or_none()
    if existing_idem_tx is not None:
        if (
            existing_idem_tx.tx_type == "admin_refund"
            and existing_idem_tx.related_tx_id == original_tx.id
        ):
            return AdminFinanceMutationOut(
                transaction=_to_tx_out(existing_idem_tx),
                star_coins=wallet.star_coins,
                moon_gems=wallet.moon_gems,
                wallet_version=wallet.version,
                idempotent_replay=True,
            )
        raise ConflictException(
            "Idempotency-Key 已被其他交易占用",
            details={"idempotency_key": idem_key},
        )

    already_refunded = (
        await db.execute(
            select(WalletTransaction).where(
                WalletTransaction.tx_type == "admin_refund",
                WalletTransaction.related_tx_id == original_tx.id,
            )
        )
    ).scalar_one_or_none()
    if already_refunded is not None:
        raise ConflictException(
            "该笔流水已完成冲正, 严禁重复冲正",
            details={
                "target_tx_id": str(original_tx.id),
                "existing_refund_tx_id": str(already_refunded.id),
            },
        )

    currency = _as_currency(original_tx.currency)
    reverse_amount = -original_tx.amount
    balance_after = _apply_locked_wallet_delta(wallet, currency, reverse_amount)

    refund_tx = WalletTransaction(
        id=uuid.uuid4(),
        user_id=original_tx.user_id,
        tx_type="admin_refund",
        currency=currency,
        amount=reverse_amount,
        balance_after=balance_after,
        idempotency_key=idem_key,
        related_tx_id=original_tx.id,
        reference_type="admin_op",
        reference_id=str(operator.id),
        description=payload.reason,
        metadata_json={
            "operator_id": str(operator.id),
            "operator_username": operator.username,
            "target_tx_id": str(original_tx.id),
            "original_tx_type": original_tx.tx_type,
            "original_amount": original_tx.amount,
            "reason": payload.reason,
        },
    )
    db.add(refund_tx)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictException(
            "该笔流水已被并发冲正或幂等键冲突",
            details={"target_tx_id": str(original_tx.id), "idempotency_key": idem_key},
        ) from exc

    await record_audit_log(
        db,
        actor_type="admin",
        actor_id=operator.id,
        actor_name=operator.username,
        action="admin:finance:refund",
        resource_type="wallet_transaction",
        resource_id=str(original_tx.id),
        status="success",
        detail={
            "refund_tx_id": str(refund_tx.id),
            "target_tx_id": str(original_tx.id),
            "user_id": str(original_tx.user_id),
            "currency": currency,
            "amount": reverse_amount,
            "balance_after": balance_after,
            "idempotency_key": idem_key,
            "reason": payload.reason,
        },
        request=request,
    )
    if commit:
        await db.commit()

    return AdminFinanceMutationOut(
        transaction=_to_tx_out(refund_tx),
        star_coins=wallet.star_coins,
        moon_gems=wallet.moon_gems,
        wallet_version=wallet.version,
        idempotent_replay=False,
    )


__all__ = [
    "adjust_user_wallet",
    "list_finance_transactions",
    "refund_wallet_transaction",
]
