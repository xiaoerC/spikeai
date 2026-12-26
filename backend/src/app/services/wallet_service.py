"""CSO 双币钱包与不可变资金账本领域服务。

单账户写账施加 FOR UPDATE 行锁, 跨账户打赏按 user_id 升序双锁消除死锁;
所有写账强制全站唯一 idempotency_key 保护, 资金流水仅追加 INSERT。

Usage:
    from app.services.wallet_service import WalletService
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Final, Literal, cast

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import (
    BadRequestException,
    ConflictException,
    InsufficientBalanceException,
    NotFoundException,
)
from app.core.response import PaginatedData
from app.models.user import DailyCheckin, UserProfile, UserWallet, WalletTransaction
from app.schemas.wallet import (
    CurrencyType,
    DailyCheckinData,
    TransferTipData,
    TransferTipRequest,
    WalletBalanceData,
    WalletTransactionData,
)

REGISTER_BONUS_STAR_COINS: Final[int] = 100
INVITE_REWARD_STAR_COINS: Final[int] = 100
DAILY_CHECKIN_BASE_REWARD: Final[int] = 50
DAILY_CHECKIN_STREAK_STEP: Final[int] = 7
DAILY_CHECKIN_STREAK_BONUS: Final[int] = 50
DAILY_CHECKIN_XP_REWARD: Final[int] = 20
TIP_CREATOR_SHARE_PERCENT: Final[int] = 90
MIN_TIP_AMOUNT, MAX_TIP_AMOUNT, XP_PER_LEVEL = 10, 1_000_000, 1000
_MIN_IDEM_LEN, _MAX_IDEM_LEN = 4, 112


def _calc_level(xp: int) -> int:
    """按线性经验步长计算成长等级 (最低 1 级)。"""
    return max(1, 1 + (max(0, xp) // XP_PER_LEVEL))


def _normalize_idem_key(raw_key: str) -> str:
    """校验并规整幂等键, 为对手方派生键预留长度余量。"""
    key = raw_key.strip()
    valid_len = _MIN_IDEM_LEN <= len(key) <= _MAX_IDEM_LEN
    if not valid_len or not key.isascii() or not key.isprintable():
        raise BadRequestException(
            f"Idempotency-Key 需为 {_MIN_IDEM_LEN}-{_MAX_IDEM_LEN} 位可见 ASCII"
        )
    return key


def _as_currency(raw: str) -> CurrencyType:
    """校验币种字段属于 star / moon。"""
    if raw not in ("star", "moon"):
        raise BadRequestException("未知币种类型", details={"currency": raw})
    return cast(Literal["star", "moon"], raw)


def _apply_delta(wallet: UserWallet, currency: CurrencyType, delta: int) -> int:
    """持锁状态下变更余额并递增版本号, 严禁余额为负。"""
    current = wallet.star_coins if currency == "star" else wallet.moon_gems
    if (updated := current + delta) < 0:
        raise InsufficientBalanceException(
            "账户余额不足",
            details={"currency": currency, "required": abs(delta), "available": current},
        )
    setattr(wallet, "star_coins" if currency == "star" else "moon_gems", updated)
    wallet.version += 1
    return updated


def _split_tip(gross_amount: int) -> tuple[int, int]:
    """按 90% 创作者实得 / 10% 平台分成精确计算整数拆分, 保证抽成 >= 10%。"""
    creator_net = (gross_amount * TIP_CREATOR_SHARE_PERCENT) // 100
    return creator_net, gross_amount - creator_net


async def _lock_wallet(db: AsyncSession, user_id: uuid.UUID) -> UserWallet:
    """对单用户钱包行施加 FOR UPDATE 悲观行锁。"""
    stmt = select(UserWallet).where(UserWallet.user_id == user_id).with_for_update()
    if (wallet := (await db.execute(stmt)).scalar_one_or_none()) is None:
        raise NotFoundException("用户钱包不存在", details={"user_id": str(user_id)})
    return wallet


async def _lock_wallets_asc(db: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, UserWallet]:
    """按 user_id 升序一次性加 FOR UPDATE 锁, 消除 AB-BA 死锁。"""
    stmt = (
        select(UserWallet).where(UserWallet.user_id.in_(sorted(set(ids))))
        .order_by(UserWallet.user_id.asc()).with_for_update()
    )
    return {row.user_id: row for row in (await db.execute(stmt)).scalars().all()}


async def _lock_profiles_asc(
    db: AsyncSession, ids: list[uuid.UUID]
) -> dict[uuid.UUID, UserProfile]:
    """按与钱包一致的 user_id 升序锁定资料行更新成长经验。"""
    stmt = (
        select(UserProfile).where(UserProfile.user_id.in_(sorted(set(ids))))
        .order_by(UserProfile.user_id.asc()).with_for_update()
    )
    return {row.user_id: row for row in (await db.execute(stmt)).scalars().all()}


async def _find_idem_tx(
    db: AsyncSession, idem_key: str, expected_user_id: uuid.UUID, *, expected_tx_type: str | None
) -> WalletTransaction | None:
    """按全局唯一幂等键查询已有流水; 跨用户占用或类型冲突时抛出 409。"""
    stmt = select(WalletTransaction).where(WalletTransaction.idempotency_key == idem_key)
    if (existing := (await db.execute(stmt)).scalar_one_or_none()) is None:
        return None
    if existing.user_id != expected_user_id:
        raise ConflictException("该 Idempotency-Key 已被其他用户占用", details={"key": idem_key})
    if expected_tx_type is not None and existing.tx_type != expected_tx_type:
        raise ConflictException("该 Idempotency-Key 已绑定其他流水类型", details={"key": idem_key})
    return existing


async def _append_tx(
    db: AsyncSession, *, user_id: uuid.UUID, tx_type: str, currency: CurrencyType,
    amount: int, balance_after: int, idempotency_key: str, tx_id: uuid.UUID | None = None,
    related_tx_id: uuid.UUID | None = None, counterparty_user_id: uuid.UUID | None = None,
    reference_type: str = "", reference_id: str = "", description: str = "",
    metadata_json: dict[str, Any] | None = None, conflict_msg: str = "幂等键冲突, 请勿重复提交",
) -> WalletTransaction:
    """向只追加账本插入单条不可变流水并 flush, 冲突时转为 409。"""
    tx = WalletTransaction(
        id=tx_id or uuid.uuid4(), user_id=user_id, tx_type=tx_type, currency=currency,
        amount=amount, balance_after=balance_after, idempotency_key=idempotency_key,
        related_tx_id=related_tx_id, counterparty_user_id=counterparty_user_id,
        reference_type=reference_type, reference_id=reference_id, description=description,
        metadata_json=dict(metadata_json or {}), created_at=datetime.now(UTC),
    )
    db.add(tx)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictException(conflict_msg, details={"idempotency_key": idempotency_key}) from exc
    return tx


async def _load_freeze_ctx(
    db: AsyncSession, freeze_tx_id: uuid.UUID, idem_key: str
) -> tuple[WalletTransaction, UserWallet, WalletTransaction | None, int]:
    """校验原预冻结流水、加锁钱包、检查幂等重放并汇总已退金额。"""
    stmt = select(WalletTransaction).where(WalletTransaction.id == freeze_tx_id)
    if (freeze_tx := (await db.execute(stmt)).scalar_one_or_none()) is None:
        raise NotFoundException("预冻结流水不存在", details={"freeze_tx_id": str(freeze_tx_id)})
    if freeze_tx.tx_type != "chat_freeze" or freeze_tx.amount >= 0:
        raise BadRequestException("目标流水不是有效的对话预冻结记录")
    wallet = await _lock_wallet(db, freeze_tx.user_id)
    if (existing := await _find_idem_tx(
        db, idem_key, freeze_tx.user_id, expected_tx_type="chat_refund"
    )):
        return freeze_tx, wallet, existing, 0
    r_stmt = select(func.coalesce(func.sum(WalletTransaction.amount), 0)).where(
        WalletTransaction.related_tx_id == freeze_tx.id, WalletTransaction.tx_type == "chat_refund"
    )
    return freeze_tx, wallet, None, int((await db.execute(r_stmt)).scalar_one() or 0)


async def _append_chat_refund(
    db: AsyncSession, freeze_tx: WalletTransaction, wallet: UserWallet, *, amount: int,
    idem_key: str, description: str, metadata: dict[str, Any], conflict_msg: str,
) -> WalletTransaction:
    """持锁原路退还冻结资金并写入关联 chat_refund 流水。"""
    currency = _as_currency(freeze_tx.currency)
    return await _append_tx(
        db, user_id=freeze_tx.user_id, tx_type="chat_refund", currency=currency, amount=amount,
        balance_after=_apply_delta(wallet, currency, amount), idempotency_key=idem_key,
        related_tx_id=freeze_tx.id, reference_type=freeze_tx.reference_type,
        reference_id=freeze_tx.reference_id, description=description, metadata_json=metadata,
        conflict_msg=conflict_msg,
    )


async def _build_tip_replay(
    db: AsyncSession, existing_tx: WalletTransaction, request: TransferTipRequest
) -> TransferTipData:
    """从已落盘打赏流水重建幂等重放结果并核对核心载荷。"""
    if (
        existing_tx.counterparty_user_id != request.recipient_user_id
        or abs(existing_tx.amount) != request.amount
        or existing_tx.currency != request.currency
    ):
        raise ConflictException("相同 Idempotency-Key 的打赏请求参数不一致")
    meta, gross = existing_tx.metadata_json or {}, abs(existing_tx.amount)
    def_net, def_fee = _split_tip(gross)
    creator_net, platform_fee = int(meta.get("creator_net_amount", def_net)), int(
        meta.get("platform_fee", def_fee)
    )
    if isinstance(raw_id := meta.get("recipient_tx_id"), str) and raw_id:
        recipient_tx_id = uuid.UUID(raw_id)
    else:
        stmt = select(WalletTransaction.id).where(
            WalletTransaction.related_tx_id == existing_tx.id,
            WalletTransaction.tx_type == "tip_receive",
        )
        if (found_id := (await db.execute(stmt)).scalar_one_or_none()) is None:
            raise ConflictException("打赏关联入账流水缺失")
        recipient_tx_id = found_id
    return TransferTipData(
        sender_tx_id=existing_tx.id, recipient_tx_id=recipient_tx_id,
        currency=_as_currency(existing_tx.currency), gross_amount=gross,
        creator_net_amount=creator_net, platform_fee=platform_fee,
        sender_balance_after=existing_tx.balance_after, recipient_user_id=request.recipient_user_id,
        player_xp_gained=int(meta.get("player_xp_gained", max(1, gross // 10))),
        creator_xp_gained=int(meta.get("creator_xp_gained", max(1, creator_net // 10))),
    )


class WalletService:
    """CSO 双币钱包与只追加不可变账本服务。"""

    @staticmethod
    async def get_balance(db: AsyncSession, user_id: uuid.UUID) -> WalletBalanceData:
        """查询用户双币余额、当日 UTC 签到状态与连续签到天数。"""
        w_stmt = select(UserWallet).where(UserWallet.user_id == user_id)
        if (wallet := (await db.execute(w_stmt)).scalar_one_or_none()) is None:
            raise NotFoundException("用户钱包不存在", details={"user_id": str(user_id)})
        c_stmt = (
            select(DailyCheckin).where(DailyCheckin.user_id == user_id)
            .order_by(DailyCheckin.checkin_date.desc()).limit(1)
        )
        latest = (await db.execute(c_stmt)).scalar_one_or_none()
        today = datetime.now(UTC).date()
        streak_dates = (today, today - timedelta(days=1))
        return WalletBalanceData(
            user_id=wallet.user_id, star_coins=wallet.star_coins, moon_gems=wallet.moon_gems,
            version=wallet.version,
            checked_in_today=latest is not None and latest.checkin_date == today,
            consecutive_checkin_days=(
                latest.consecutive_days if latest and latest.checkin_date in streak_dates else 0
            ),
        )

    @staticmethod
    async def list_transactions(
        db: AsyncSession, user_id: uuid.UUID, *, page: int = 1, page_size: int = 20,
        currency: CurrencyType | None = None, tx_type: str | None = None,
    ) -> PaginatedData[WalletTransactionData]:
        """分页查询用户只追加不可变资金流水 (按创建时间倒序)。"""
        filters = [WalletTransaction.user_id == user_id]
        if currency is not None:
            filters.append(WalletTransaction.currency == currency)
        if tx_type is not None and tx_type.strip():
            filters.append(WalletTransaction.tx_type == tx_type.strip())
        cnt_stmt = select(func.count(WalletTransaction.id)).where(*filters)
        total = int((await db.execute(cnt_stmt)).scalar_one() or 0)
        stmt = (
            select(WalletTransaction).where(*filters)
            .order_by(WalletTransaction.created_at.desc(), WalletTransaction.id.desc())
            .offset((page - 1) * page_size).limit(page_size)
        )
        rows = (await db.execute(stmt)).scalars().all()
        return PaginatedData[WalletTransactionData](
            items=[WalletTransactionData.model_validate(r) for r in rows],
            total=total, page=page, page_size=page_size, has_more=(page * page_size) < total,
        )

    @staticmethod
    async def credit_wallet(
        db: AsyncSession, *, user_id: uuid.UUID, currency: CurrencyType, amount: int,
        tx_type: str, idempotency_key: str, counterparty_user_id: uuid.UUID | None = None,
        related_tx_id: uuid.UUID | None = None, reference_type: str = "", reference_id: str = "",
        description: str = "", metadata_json: dict[str, Any] | None = None,
    ) -> WalletTransaction:
        """在当前事务内以 FOR UPDATE 锁原子入账并追加不可变流水 (由调用方提交事务)。"""
        if amount <= 0:
            raise BadRequestException("入账金额必须为正整数")
        idem_key = _normalize_idem_key(idempotency_key)
        wallet = await _lock_wallet(db, user_id)
        if (existing := await _find_idem_tx(db, idem_key, user_id, expected_tx_type=tx_type)):
            return existing
        return await _append_tx(
            db, user_id=user_id, tx_type=tx_type, currency=currency, amount=amount,
            balance_after=_apply_delta(wallet, currency, amount), idempotency_key=idem_key,
            related_tx_id=related_tx_id, counterparty_user_id=counterparty_user_id,
            reference_type=reference_type, reference_id=reference_id, description=description,
            metadata_json=metadata_json,
        )

    @staticmethod
    async def claim_daily_checkin(
        db: AsyncSession, *, user_id: uuid.UUID, idempotency_key: str, commit: bool = True
    ) -> DailyCheckinData:
        """每日签到: 锁钱包 -> 判重 -> 计算连续天数与满 7 天额外奖励 -> 写流水与经验。"""
        idem_key = _normalize_idem_key(idempotency_key)
        wallet = await _lock_wallet(db, user_id)
        existing = await _find_idem_tx(db, idem_key, user_id, expected_tx_type="daily_checkin")
        if existing is not None:
            rec_stmt = select(DailyCheckin).where(DailyCheckin.transaction_id == existing.id)
            if (rec := (await db.execute(rec_stmt)).scalar_one_or_none()) is None:
                raise ConflictException("签到幂等流水缺少对应签到记录")
            return DailyCheckinData(
                checkin_date=rec.checkin_date, reward_star_coins=rec.reward_star_coins,
                consecutive_days=rec.consecutive_days,
                is_streak_bonus=(rec.consecutive_days % DAILY_CHECKIN_STREAK_STEP == 0),
                star_coins_balance=existing.balance_after, transaction_id=existing.id,
                player_xp_gained=DAILY_CHECKIN_XP_REWARD,
            )

        today = datetime.now(UTC).date()
        r_stmt = select(DailyCheckin).where(
            DailyCheckin.user_id == user_id,
            DailyCheckin.checkin_date.in_([today, today - timedelta(days=1)]),
        )
        by_date = {r.checkin_date: r for r in (await db.execute(r_stmt)).scalars().all()}
        if today in by_date:
            raise ConflictException("今日已完成签到, 请明日再来")
        prev = by_date.get(today - timedelta(days=1))
        streak = prev.consecutive_days + 1 if prev is not None else 1
        is_bonus = streak % DAILY_CHECKIN_STREAK_STEP == 0
        reward = DAILY_CHECKIN_BASE_REWARD + (DAILY_CHECKIN_STREAK_BONUS if is_bonus else 0)
        new_balance = _apply_delta(wallet, "star", reward)

        tx = await _append_tx(
            db, user_id=user_id, tx_type="daily_checkin", currency="star", amount=reward,
            balance_after=new_balance, idempotency_key=idem_key, reference_type="daily_checkin",
            reference_id=today.isoformat(), description=f"每日签到奖励 (连续第 {streak} 天)",
            metadata_json={"consecutive_days": streak, "is_streak_bonus": is_bonus},
            conflict_msg="今日已完成签到或幂等键冲突",
        )
        db.add(DailyCheckin(
            id=uuid.uuid4(), user_id=user_id, checkin_date=today, reward_star_coins=reward,
            consecutive_days=streak, transaction_id=tx.id, created_at=datetime.now(UTC),
        ))
        if (profile := (await _lock_profiles_asc(db, [user_id])).get(user_id)) is not None:
            profile.player_xp += DAILY_CHECKIN_XP_REWARD
            profile.player_level = _calc_level(profile.player_xp)
        try:
            await db.flush()
            if commit:
                await db.commit()
        except IntegrityError as exc:
            raise ConflictException("今日已完成签到或幂等键冲突") from exc
        return DailyCheckinData(
            checkin_date=today, reward_star_coins=reward, consecutive_days=streak,
            is_streak_bonus=is_bonus, star_coins_balance=new_balance,
            transaction_id=tx.id, player_xp_gained=DAILY_CHECKIN_XP_REWARD,
        )

    @staticmethod
    async def transfer_tip(
        db: AsyncSession, *, sender_id: uuid.UUID, request: TransferTipRequest,
        idempotency_key: str, commit: bool = True,
    ) -> TransferTipData:
        """跨账户打赏: 升序锁双方钱包与资料, 执行 90/10 分成并追加双边不可变流水。"""
        idem_key, recipient_id = _normalize_idem_key(idempotency_key), request.recipient_user_id
        if sender_id == recipient_id:
            raise BadRequestException("不能给自己打赏")
        if not (MIN_TIP_AMOUNT <= request.amount <= MAX_TIP_AMOUNT):
            raise BadRequestException(f"打赏金额必须在 {MIN_TIP_AMOUNT} 至 {MAX_TIP_AMOUNT} 之间")

        ordered_ids = sorted([sender_id, recipient_id])
        wallets = await _lock_wallets_asc(db, ordered_ids)
        if (existing := await _find_idem_tx(db, idem_key, sender_id, expected_tx_type="tip_send")):
            return await _build_tip_replay(db, existing, request)

        sender_wallet, recipient_wallet = wallets.get(sender_id), wallets.get(recipient_id)
        if sender_wallet is None or recipient_wallet is None:
            missing_id = sender_id if sender_wallet is None else recipient_id
            msg = "付款方钱包不存在" if sender_wallet is None else "受赏用户不存在"
            raise NotFoundException(msg, details={"user_id": str(missing_id)})

        creator_net, platform_fee = _split_tip(request.amount)
        sender_bal = _apply_delta(sender_wallet, request.currency, -request.amount)
        recipient_bal = _apply_delta(recipient_wallet, request.currency, creator_net)
        player_xp, creator_xp = max(1, request.amount // 10), max(1, creator_net // 10)

        profiles = await _lock_profiles_asc(db, ordered_ids)
        if (s_prof := profiles.get(sender_id)) is not None:
            s_prof.player_xp += player_xp
            s_prof.player_level = _calc_level(s_prof.player_xp)
        if (r_prof := profiles.get(recipient_id)) is not None:
            r_prof.creator_xp += creator_xp
            r_prof.creator_level = _calc_level(r_prof.creator_xp)

        s_tx_id, r_tx_id = uuid.uuid4(), uuid.uuid4()
        note_sfx = f": {request.note}" if request.note else ""
        meta: dict[str, Any] = {
            "gross_amount": request.amount, "creator_net_amount": creator_net,
            "platform_fee": platform_fee, "note": request.note,
        }
        s_meta = {
            **meta, "recipient_tx_id": str(r_tx_id),
            "player_xp_gained": player_xp, "creator_xp_gained": creator_xp,
        }
        await _append_tx(
            db, tx_id=s_tx_id, user_id=sender_id, tx_type="tip_send", currency=request.currency,
            amount=-request.amount, balance_after=sender_bal, idempotency_key=idem_key,
            counterparty_user_id=recipient_id, reference_type=request.reference_type,
            reference_id=request.reference_id, description=f"打赏支出{note_sfx}",
            metadata_json=s_meta, conflict_msg="打赏幂等键冲突, 请勿重复提交",
        )
        await _append_tx(
            db, tx_id=r_tx_id, user_id=recipient_id, tx_type="tip_receive",
            currency=request.currency, amount=creator_net, balance_after=recipient_bal,
            idempotency_key=f"{idem_key}:recipient", related_tx_id=s_tx_id,
            counterparty_user_id=sender_id, reference_type=request.reference_type,
            reference_id=request.reference_id, description=f"收到打赏分成 (90%){note_sfx}",
            metadata_json=meta, conflict_msg="打赏幂等键冲突, 请勿重复提交",
        )
        if commit:
            await db.commit()
        return TransferTipData(
            sender_tx_id=s_tx_id, recipient_tx_id=r_tx_id, currency=request.currency,
            gross_amount=request.amount, creator_net_amount=creator_net, platform_fee=platform_fee,
            sender_balance_after=sender_bal, recipient_user_id=recipient_id,
            player_xp_gained=player_xp, creator_xp_gained=creator_xp,
        )

    @staticmethod
    async def freeze_for_chat(
        db: AsyncSession, user_id: uuid.UUID, currency: CurrencyType, amount: int,
        idempotency_key: str, run_id: str, description: str = "",
    ) -> WalletTransaction:
        """三段短事务对话预冻结: 行锁扣减预估额度并写入负额 chat_freeze 流水。"""
        if amount <= 0:
            raise BadRequestException("预冻结金额必须为正整数")
        idem_key = _normalize_idem_key(idempotency_key)
        wallet = await _lock_wallet(db, user_id)
        if (existing := await _find_idem_tx(db, idem_key, user_id, expected_tx_type="chat_freeze")):
            return existing
        return await _append_tx(
            db, user_id=user_id, tx_type="chat_freeze", currency=currency, amount=-amount,
            balance_after=_apply_delta(wallet, currency, -amount), idempotency_key=idem_key,
            reference_type="chat_run", reference_id=run_id,
            description=description or f"流式对话预冻结 ({run_id})",
            metadata_json={"run_id": run_id, "frozen_amount": amount},
            conflict_msg="对话预冻结幂等键冲突",
        )

    @staticmethod
    async def refund_chat_freeze(
        db: AsyncSession, freeze_tx_id: uuid.UUID, idempotency_key: str, reason: str = ""
    ) -> WalletTransaction:
        """三段短事务对话全额解冻退回: 原路退还剩余冻结金额并关联原 chat_freeze 流水。"""
        idem_key = _normalize_idem_key(idempotency_key)
        freeze_tx, wallet, existing, refunded = await _load_freeze_ctx(db, freeze_tx_id, idem_key)
        if existing is not None:
            return existing
        if (remaining := abs(freeze_tx.amount) - refunded) <= 0:
            raise ConflictException("该预冻结流水已完成退回或结算")
        return await _append_chat_refund(
            db, freeze_tx, wallet, amount=remaining, idem_key=idem_key,
            description=reason or f"流式对话预冻结退回 ({freeze_tx.reference_id})",
            metadata={"freeze_tx_id": str(freeze_tx.id), "refund_amount": remaining},
            conflict_msg="对话退款幂等键冲突",
        )

    @staticmethod
    async def settle_chat_freeze(
        db: AsyncSession, freeze_tx_id: uuid.UUID, actual_amount: int,
        idempotency_key: str, description: str = "",
    ) -> WalletTransaction | None:
        """三段短事务对话按实耗退差: actual_amount < frozen 时退差额并写 chat_refund。"""
        if actual_amount < 0:
            raise BadRequestException("实耗金额不能为负数")
        idem_key = _normalize_idem_key(idempotency_key)
        freeze_tx, wallet, existing, refunded = await _load_freeze_ctx(db, freeze_tx_id, idem_key)
        if existing is not None:
            return existing
        if actual_amount > (frozen := abs(freeze_tx.amount)):
            raise BadRequestException("实耗金额不得超过预冻结金额")
        if refunded > 0:
            raise ConflictException("该预冻结流水已存在退回或结算记录")
        if (refund_diff := frozen - actual_amount) == 0:
            return None
        return await _append_chat_refund(
            db, freeze_tx, wallet, amount=refund_diff, idem_key=idem_key,
            description=description or f"流式对话结算退差 (预冻结 {frozen}, 实耗 {actual_amount})",
            metadata={"freeze_tx_id": str(freeze_tx.id), "frozen": frozen, "actual": actual_amount},
            conflict_msg="对话结算退差幂等键冲突",
        )


freeze_for_chat = WalletService.freeze_for_chat
refund_chat_freeze = WalletService.refund_chat_freeze
settle_chat_freeze = WalletService.settle_chat_freeze

__all__ = [
    "DAILY_CHECKIN_BASE_REWARD", "DAILY_CHECKIN_STREAK_BONUS", "DAILY_CHECKIN_STREAK_STEP",
    "DAILY_CHECKIN_XP_REWARD", "INVITE_REWARD_STAR_COINS", "MAX_TIP_AMOUNT", "MIN_TIP_AMOUNT",
    "REGISTER_BONUS_STAR_COINS", "TIP_CREATOR_SHARE_PERCENT", "WalletService",
    "freeze_for_chat", "refund_chat_freeze", "settle_chat_freeze",
]
