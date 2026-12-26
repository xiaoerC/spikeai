"""真实 PostgreSQL 16 (pgvector) 双账号防篡改与高并发资金账本集成测试。

当环境变量 ``SPIKEAI_RUN_PG_INTEGRATION != "1"`` 时自动跳过; 开启后连接真实 PG 16 验证:
1. 运行时账号 (``POSTGRES_APP_USER``) 对 ``audit_logs`` 与 ``wallet_transactions``
   仅具 ``SELECT/INSERT`` 权限, ``UPDATE/DELETE`` 必触发 ``InsufficientPrivilegeError``;
2. 真实 ``asyncio.gather`` 10 路并发每日签到仅成功 1 次且余额精确增加 50;
3. 真实 ``asyncio.gather`` 10 轮 A->B 与 B->A 交叉互赏零死锁、总余额守恒且流水精确匹配;
4. 真实 5 路并发对同一流水发起反向冲正仅成功 1 次, 并验证 ``uq_wallet_tx_refund_once`` 强拦截。
"""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import AsyncIterator

import asyncpg
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import get_settings
from app.core.errors import ConflictException
from app.core.security import hash_password
from app.models.admin import AdminUser, AuditLog
from app.models.user import DailyCheckin, User, UserProfile, UserWallet, WalletTransaction
from app.schemas.admin_finance import AdminFinanceRefundRequest
from app.schemas.wallet import TransferTipRequest
from app.services.admin_finance_service import refund_wallet_transaction
from app.services.wallet_service import DAILY_CHECKIN_BASE_REWARD, WalletService

pytestmark = pytest.mark.pg_integration


def _require_pg_integration_enabled() -> None:
    if os.environ.get("SPIKEAI_RUN_PG_INTEGRATION") != "1":
        pytest.skip("设置 SPIKEAI_RUN_PG_INTEGRATION=1 以运行真实 PostgreSQL 16 集成测试")


def _is_insufficient_privilege(exc: ProgrammingError) -> bool:
    """判断 SQLAlchemy ``ProgrammingError`` 是否由 PG 权限不足 (SQLSTATE 42501) 触发。"""
    orig = exc.orig
    if orig is None:
        return False
    if isinstance(orig, asyncpg.InsufficientPrivilegeError):
        return True
    cause = getattr(orig, "__cause__", None)
    if isinstance(cause, asyncpg.InsufficientPrivilegeError):
        return True
    sqlstate = getattr(orig, "sqlstate", None) or getattr(cause, "sqlstate", None)
    return sqlstate == "42501" or "permission denied" in str(exc).lower()


@pytest.fixture
async def pg_session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """基于当前运行配置 ``DATABASE_URL`` 创建独立异步引擎与会话工厂。"""
    _require_pg_integration_enabled()
    settings = get_settings()
    engine = create_async_engine(
        settings.DATABASE_URL,
        pool_size=25,
        max_overflow=15,
        pool_pre_ping=True,
    )
    factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    try:
        yield factory
    finally:
        await engine.dispose()


async def _create_test_user(
    factory: async_sessionmaker[AsyncSession],
    *,
    star_coins: int = 0,
    moon_gems: int = 0,
) -> User:
    """在真实 PG 中创建隔离测试用户、资料与双币钱包。"""
    tag = uuid.uuid4().hex[:12]
    hashed = await hash_password("PgTestPass123")
    user = User(
        id=uuid.uuid4(),
        email=f"pg_test_{tag}@spikeai.example",
        hashed_password=hashed,
        status="active",
        invite_code=f"PG{tag.upper()}",
    )
    profile = UserProfile(
        user_id=user.id,
        username=f"pg_user_{tag}",
    )
    wallet = UserWallet(
        user_id=user.id,
        star_coins=star_coins,
        moon_gems=moon_gems,
        version=0,
    )
    async with factory() as db, db.begin():
        db.add_all([user, profile, wallet])
    return user


async def _create_test_superadmin(factory: async_sessionmaker[AsyncSession]) -> AdminUser:
    """在真实 PG 中创建隔离测试超管操作者。"""
    tag = uuid.uuid4().hex[:12]
    admin = AdminUser(
        id=uuid.uuid4(),
        username=f"pg_adm_{tag}",
        email=f"pg_adm_{tag}@spikeai.example",
        hashed_password=await hash_password("PgAdminPass123"),
        display_name=f"PG Admin {tag}",
        is_super_admin=True,
        status="active",
    )
    async with factory() as db, db.begin():
        db.add(admin)
    return admin


async def test_pg_dual_account_append_only_protection(
    pg_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """运行时最小权限账号可 INSERT 审计与资金账本, 但 UPDATE / DELETE 必报权限不足。"""
    user = await _create_test_user(pg_session_factory, star_coins=100)

    # 1. audit_logs: INSERT 成功, UPDATE / DELETE 触发 InsufficientPrivilegeError
    audit_id = uuid.uuid4()
    async with pg_session_factory() as db, db.begin():
        db.add(
            AuditLog(
                id=audit_id,
                actor_type="system",
                actor_id=None,
                actor_name="pg_integration",
                action="test:append_only",
                resource_type="audit_log",
                resource_id=str(audit_id),
                status="success",
                detail_json={"probe": True},
            )
        )

    async with pg_session_factory() as db:
        with pytest.raises(ProgrammingError) as exc_upd_audit:
            await db.execute(
                text("UPDATE audit_logs SET status = 'failed' WHERE id = :id"),
                {"id": audit_id},
            )
        await db.rollback()
    assert _is_insufficient_privilege(exc_upd_audit.value)

    async with pg_session_factory() as db:
        with pytest.raises(ProgrammingError) as exc_del_audit:
            await db.execute(text("DELETE FROM audit_logs WHERE id = :id"), {"id": audit_id})
        await db.rollback()
    assert _is_insufficient_privilege(exc_del_audit.value)

    # 2. wallet_transactions: INSERT 成功, UPDATE / DELETE 触发 InsufficientPrivilegeError
    tx_id = uuid.uuid4()
    async with pg_session_factory() as db, db.begin():
        db.add(
            WalletTransaction(
                id=tx_id,
                user_id=user.id,
                tx_type="admin_adjust",
                currency="star",
                amount=10,
                balance_after=110,
                idempotency_key=f"pg-append-only-{tx_id.hex}",
                description="双账号防篡改测试",
            )
        )

    async with pg_session_factory() as db:
        with pytest.raises(ProgrammingError) as exc_upd_tx:
            await db.execute(
                text("UPDATE wallet_transactions SET amount = 999 WHERE id = :id"),
                {"id": tx_id},
            )
        await db.rollback()
    assert _is_insufficient_privilege(exc_upd_tx.value)

    async with pg_session_factory() as db:
        with pytest.raises(ProgrammingError) as exc_del_tx:
            await db.execute(
                text("DELETE FROM wallet_transactions WHERE id = :id"),
                {"id": tx_id},
            )
        await db.rollback()
    assert _is_insufficient_privilege(exc_del_tx.value)


async def test_pg_concurrent_ten_way_daily_checkin_succeeds_exactly_once(
    pg_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """真实 10 路并发每日签到仅允许成功 1 次, 余额精确增加 50 星元。"""
    user = await _create_test_user(pg_session_factory, star_coins=0)
    run_tag = uuid.uuid4().hex[:10]

    async def _worker(idx: int) -> object:
        async with pg_session_factory() as db:
            try:
                return await WalletService.claim_daily_checkin(
                    db,
                    user_id=user.id,
                    idempotency_key=f"pg-checkin-{run_tag}-{idx}",
                    commit=True,
                )
            except Exception as exc:
                await db.rollback()
                return exc

    results = await asyncio.gather(*(_worker(i) for i in range(10)))
    successes = [r for r in results if not isinstance(r, Exception)]
    conflicts = [r for r in results if isinstance(r, ConflictException)]
    unexpected = [
        r for r in results if isinstance(r, Exception) and not isinstance(r, ConflictException)
    ]

    assert not unexpected, f"出现非预期异常: {unexpected}"
    assert len(successes) == 1
    assert len(conflicts) == 9

    async with pg_session_factory() as db:
        wallet = (
            await db.execute(select(UserWallet).where(UserWallet.user_id == user.id))
        ).scalar_one()
        checkin_count = int(
            (
                await db.execute(
                    select(func.count(DailyCheckin.id)).where(DailyCheckin.user_id == user.id)
                )
            ).scalar_one()
        )
        tx_count = int(
            (
                await db.execute(
                    select(func.count(WalletTransaction.id)).where(
                        WalletTransaction.user_id == user.id,
                        WalletTransaction.tx_type == "daily_checkin",
                    )
                )
            ).scalar_one()
        )

    assert wallet.star_coins == DAILY_CHECKIN_BASE_REWARD == 50
    assert checkin_count == 1
    assert tx_count == 1


async def test_pg_concurrent_cross_tips_ten_rounds_zero_deadlock_and_conservation(
    pg_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """真实并发 A->B 与 B->A 交叉互赏 10 轮 (20 笔并发) 零死锁、总余额守恒且流水精确匹配。"""
    initial_coins = 10_000
    rounds = 10
    tip_amount = 100
    user_a = await _create_test_user(pg_session_factory, star_coins=initial_coins)
    user_b = await _create_test_user(pg_session_factory, star_coins=initial_coins)
    run_tag = uuid.uuid4().hex[:10]

    async def _send_tip(sender_id: uuid.UUID, recipient_id: uuid.UUID, key: str) -> object:
        async with pg_session_factory() as db:
            try:
                return await WalletService.transfer_tip(
                    db,
                    sender_id=sender_id,
                    request=TransferTipRequest(
                        recipient_user_id=recipient_id,
                        currency="star",
                        amount=tip_amount,
                        reference_type="creator",
                        reference_id=run_tag,
                        note="交叉互赏压测",
                    ),
                    idempotency_key=key,
                    commit=True,
                )
            except Exception as exc:
                await db.rollback()
                return exc

    tasks = []
    for idx in range(rounds):
        tasks.append(_send_tip(user_a.id, user_b.id, f"pg-tip-{run_tag}-ab-{idx}"))
        tasks.append(_send_tip(user_b.id, user_a.id, f"pg-tip-{run_tag}-ba-{idx}"))

    results = await asyncio.gather(*tasks)
    errors = [r for r in results if isinstance(r, Exception)]
    assert not errors, f"交叉互赏并发出现死锁或异常: {errors}"
    assert len(results) == rounds * 2

    total_platform_fee = sum(getattr(r, "platform_fee", 0) for r in results)
    expected_per_user = initial_coins - (rounds * tip_amount) + (rounds * 90)

    async with pg_session_factory() as db:
        wallet_a = (
            await db.execute(select(UserWallet).where(UserWallet.user_id == user_a.id))
        ).scalar_one()
        wallet_b = (
            await db.execute(select(UserWallet).where(UserWallet.user_id == user_b.id))
        ).scalar_one()
        txs_a = list(
            (
                await db.execute(
                    select(WalletTransaction).where(WalletTransaction.user_id == user_a.id)
                )
            )
            .scalars()
            .all()
        )
        txs_b = list(
            (
                await db.execute(
                    select(WalletTransaction).where(WalletTransaction.user_id == user_b.id)
                )
            )
            .scalars()
            .all()
        )

    assert wallet_a.star_coins == expected_per_user
    assert wallet_b.star_coins == expected_per_user
    assert wallet_a.star_coins + wallet_b.star_coins + total_platform_fee == initial_coins * 2
    assert len(txs_a) == rounds * 2
    assert len(txs_b) == rounds * 2
    assert sum(tx.amount for tx in txs_a) == wallet_a.star_coins - initial_coins
    assert sum(tx.amount for tx in txs_b) == wallet_b.star_coins - initial_coins


async def test_pg_concurrent_five_way_refund_blocked_by_unique_partial_index(
    pg_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """5 路并发反向冲正同一流水仅成功 1 次, 且数据库 uq_wallet_tx_refund_once 强拦截二次插入。"""
    user = await _create_test_user(pg_session_factory, star_coins=500)
    operator = await _create_test_superadmin(pg_session_factory)
    run_tag = uuid.uuid4().hex[:10]

    original_tx_id = uuid.uuid4()
    async with pg_session_factory() as db, db.begin():
        db.add(
            WalletTransaction(
                id=original_tx_id,
                user_id=user.id,
                tx_type="chat_freeze",
                currency="star",
                amount=-100,
                balance_after=500,
                idempotency_key=f"pg-orig-freeze-{run_tag}",
                description="待并发冲正的原扣费单据",
            )
        )

    async def _refund_worker(idx: int) -> object:
        async with pg_session_factory() as db:
            try:
                return await refund_wallet_transaction(
                    db,
                    operator=operator,
                    payload=AdminFinanceRefundRequest(
                        target_tx_id=original_tx_id,
                        reason=f"5 路并发冲正 #{idx}",
                    ),
                    idempotency_key=f"pg-refund-{run_tag}-{idx}",
                    commit=True,
                )
            except Exception as exc:
                await db.rollback()
                return exc

    results = await asyncio.gather(*(_refund_worker(i) for i in range(5)))
    successes = [r for r in results if not isinstance(r, Exception)]
    conflicts = [r for r in results if isinstance(r, ConflictException)]
    unexpected = [
        r for r in results if isinstance(r, Exception) and not isinstance(r, ConflictException)
    ]

    assert not unexpected, f"出现非预期异常: {unexpected}"
    assert len(successes) == 1
    assert len(conflicts) == 4

    async with pg_session_factory() as db:
        wallet = (
            await db.execute(select(UserWallet).where(UserWallet.user_id == user.id))
        ).scalar_one()
        refund_count = int(
            (
                await db.execute(
                    select(func.count(WalletTransaction.id)).where(
                        WalletTransaction.tx_type == "admin_refund",
                        WalletTransaction.related_tx_id == original_tx_id,
                    )
                )
            ).scalar_one()
        )

    assert wallet.star_coins == 600
    assert refund_count == 1

    # 直接绕过应用层预检, 验证数据库部分唯一索引 uq_wallet_tx_refund_once 物理兜底拦截
    async with pg_session_factory() as db:
        db.add(
            WalletTransaction(
                id=uuid.uuid4(),
                user_id=user.id,
                tx_type="admin_refund",
                currency="star",
                amount=100,
                balance_after=700,
                idempotency_key=f"pg-refund-direct-dup-{run_tag}",
                related_tx_id=original_tx_id,
                description="直接验证 uq_wallet_tx_refund_once",
            )
        )
        with pytest.raises(IntegrityError) as exc_dup:
            await db.flush()
        await db.rollback()
    assert "uq_wallet_tx_refund_once" in str(exc_dup.value)
