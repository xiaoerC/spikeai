"""C 端认证、用户资料与 CSO 双币钱包资金账本纯单元隔离测试。

使用进程内轻量模拟会话 (零 PG/Redis 依赖), 重点验证:
- 跨账户打赏按 ``sorted([sender_id, recipient_id])`` 升序施加 ``FOR UPDATE`` 锁防 AB-BA 死锁;
- 打赏禁止自赏、最低 10 币起赏校验、90/10 分成精确计算与双边不可变流水;
- 幂等键同用户重放返回一致结果、跨用户占用抛出 ``ConflictException``;
- 每日签到连续天数与满 7 天额外奖励、以及三段短事务对话预冻结/退差/全额解冻;
- Refresh Token 重放攻击触发同 ``family_id`` 全族吊销、改密递增 ``token_version``;
- REST 路由缺失 ``Idempotency-Key``、跨端 JWT 与未认证返回规范 400/401 ``ApiResponse``。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from httpx import ASGITransport
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql
from sqlalchemy.sql.elements import Null

from app.api.v1.auth import router as auth_router
from app.api.v1.user import router as user_router
from app.api.v1.wallet import router as wallet_router
from app.core.database import get_async_db
from app.core.errors import (
    BadRequestException,
    ConflictException,
    ErrorCode,
    InsufficientBalanceException,
    UnauthorizedException,
)
from app.core.rate_limit import clear_memory_buckets
from app.core.security import (
    CLIENT_AUDIENCE,
    clear_memory_blacklist,
    create_admin_access_token,
    create_client_access_token,
    hash_password,
    hash_refresh_token,
    is_jti_revoked,
)
from app.main import create_application
from app.models.admin import AuditLog
from app.models.user import (
    DailyCheckin,
    RefreshToken,
    User,
    UserProfile,
    UserWallet,
    WalletTransaction,
)
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
)
from app.schemas.user import UpdateProfileRequest
from app.schemas.wallet import TransferTipRequest
from app.services.auth_service import AuthService
from app.services.user_service import UserService
from app.services.wallet_service import WalletService


@pytest.fixture(autouse=True)
def _isolate_redis_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """隔离本地 Redis 探测耗时, 在纯单元测试中快速触发内存黑名单与内存限流桶。"""
    clear_memory_blacklist()
    clear_memory_buckets()

    def _raise_offline() -> Any:
        raise OSError("unit-test-offline-redis")

    monkeypatch.setattr("app.core.security.get_redis_client", _raise_offline)
    monkeypatch.setattr("app.core.rate_limit.get_redis_client", _raise_offline)


class _FakeScalarResult:
    """模拟 SQLAlchemy ``ScalarResult`` 集合接口。"""

    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)


class _FakeExecuteResult:
    """模拟 SQLAlchemy ``Result`` 单行与列表读取接口。"""

    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalar_one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None

    def scalar_one(self) -> Any:
        assert self._rows, "期望至少一条标量结果"
        return self._rows[0]

    def scalars(self) -> _FakeScalarResult:
        return _FakeScalarResult(self._rows)


def _extract_conditions(stmt: Any) -> list[tuple[str, str, Any]]:
    """从 SQLAlchemy Select 的 where 子句中提取 ``(列名, 操作符, 值)`` 条件列表。"""
    conditions: list[tuple[str, str, Any]] = []

    def _walk(expr: Any) -> None:
        if expr is None:
            return
        clauses = getattr(expr, "clauses", None)
        if clauses is not None:
            for child in clauses:
                _walk(child)
            return
        left = getattr(expr, "left", None)
        right = getattr(expr, "right", None)
        operator = getattr(expr, "operator", None)
        if left is None or operator is None:
            return
        col_name = getattr(left, "name", str(left))
        op_name = getattr(operator, "__name__", str(operator))
        val = None if isinstance(right, Null) else getattr(right, "value", right)
        conditions.append((col_name, op_name, val))

    for criterion in getattr(stmt, "_where_criteria", ()):
        _walk(criterion)
    return conditions


def _matches_conditions(obj: Any, conditions: list[tuple[str, str, Any]]) -> bool:
    """判断内存 ORM 实例是否满足解析出的 WHERE 过滤条件。"""
    for col, op_name, val in conditions:
        actual = getattr(obj, col, None)
        if op_name in ("eq", "is_"):
            if actual != val:
                return False
        elif op_name in ("ne", "is_not"):
            if actual == val:
                return False
        elif op_name == "in_op":
            if actual not in val:
                return False
        elif op_name == "gt":
            if actual is None or not (actual > val):
                return False
        elif op_name == "lt" and (actual is None or not (actual < val)):
            return False
    return True


class FakeAsyncSession:
    """进程内轻量异步数据库会话模拟器, 记录全部执行 SQL 便于断言锁序与不可变约束。"""

    def __init__(self) -> None:
        self.users: list[User] = []
        self.profiles: list[UserProfile] = []
        self.wallets: list[UserWallet] = []
        self.transactions: list[WalletTransaction] = []
        self.checkins: list[DailyCheckin] = []
        self.refresh_tokens: list[RefreshToken] = []
        self.audit_logs: list[AuditLog] = []
        self.executed_sql: list[tuple[str, dict[str, Any]]] = []
        self.commit_count: int = 0
        self.flush_count: int = 0

    def _store_for(self, entity: type[Any]) -> list[Any]:
        mapping: dict[type[Any], list[Any]] = {
            User: self.users,
            UserProfile: self.profiles,
            UserWallet: self.wallets,
            WalletTransaction: self.transactions,
            DailyCheckin: self.checkins,
            RefreshToken: self.refresh_tokens,
            AuditLog: self.audit_logs,
        }
        return mapping[entity]

    def add(self, instance: Any) -> None:
        store = self._store_for(type(instance))
        if instance not in store:
            store.append(instance)

    def add_all(self, instances: list[Any]) -> None:
        for item in instances:
            self.add(item)

    async def flush(self) -> None:
        self.flush_count += 1

    async def commit(self) -> None:
        self.commit_count += 1

    async def rollback(self) -> None:
        return None

    async def execute(self, stmt: Any) -> _FakeExecuteResult:
        compiled = stmt.compile(dialect=postgresql.dialect())
        self.executed_sql.append((str(compiled), dict(compiled.params)))

        sql_text = str(compiled)
        conditions = _extract_conditions(stmt)

        # 处理聚合函数 (COUNT / COALESCE(SUM(...)))
        if "count(" in sql_text.lower():
            entity = self._infer_entity_from_sql(sql_text)
            rows = [r for r in self._store_for(entity) if _matches_conditions(r, conditions)]
            return _FakeExecuteResult([len(rows)])

        if "sum(" in sql_text.lower():
            entity = self._infer_entity_from_sql(sql_text)
            rows = [r for r in self._store_for(entity) if _matches_conditions(r, conditions)]
            total = sum(int(getattr(r, "amount", 0)) for r in rows)
            return _FakeExecuteResult([total])

        # 处理单列投影或整实体查询
        col_descs = getattr(stmt, "column_descriptions", [])
        entity = col_descs[0]["entity"] if col_descs and col_descs[0].get("entity") else None
        if entity is None:
            entity = self._infer_entity_from_sql(sql_text)

        rows = [r for r in self._store_for(entity) if _matches_conditions(r, conditions)]

        # 排序支持 (user_id ASC / checkin_date DESC / created_at DESC)
        if "ORDER BY user_wallets.user_id ASC" in sql_text or (
            "ORDER BY user_profiles.user_id ASC" in sql_text
        ):
            rows.sort(key=lambda r: r.user_id)
        elif "ORDER BY daily_checkins.checkin_date DESC" in sql_text:
            rows.sort(key=lambda r: r.checkin_date, reverse=True)
        elif "ORDER BY wallet_transactions.created_at DESC" in sql_text:
            rows.sort(key=lambda r: (r.created_at, r.id), reverse=True)

        # 单列投影 (例如 select(User.id) / select(User.invite_code) / select(WalletTransaction.id))
        if col_descs and col_descs[0].get("expr") is not None:
            expr = col_descs[0]["expr"]
            col_name = getattr(expr, "name", None)
            if isinstance(col_name, str) and hasattr(entity, col_name):
                rows = [getattr(r, col_name) for r in rows]

        return _FakeExecuteResult(rows)

    @staticmethod
    def _infer_entity_from_sql(sql_text: str) -> type[Any]:
        table_map: tuple[tuple[str, type[Any]], ...] = (
            ("FROM wallet_transactions", WalletTransaction),
            ("FROM daily_checkins", DailyCheckin),
            ("FROM user_wallets", UserWallet),
            ("FROM user_profiles", UserProfile),
            ("FROM refresh_tokens", RefreshToken),
            ("FROM audit_logs", AuditLog),
            ("FROM users", User),
        )
        for marker, model in table_map:
            if marker in sql_text:
                return model
        msg = f"无法从测试 SQL 推断实体表: {sql_text}"
        raise AssertionError(msg)


def _seed_user(
    db: FakeAsyncSession,
    *,
    user_id: uuid.UUID | None = None,
    email: str = "alice@example.com",
    username: str = "Alice",
    invite_code: str = "NAR-ALIC",
    star_coins: int = 500,
    moon_gems: int = 100,
    hashed_password: str | None = None,
    status: str = "active",
) -> User:
    """在内存模拟会话中创建带 profile 与 wallet 关联的测试用户。"""
    uid = user_id or uuid.uuid4()
    now = datetime.now(UTC)
    user = User(
        id=uid,
        email=email,
        hashed_password=hashed_password or "placeholder-hash",
        status=status,
        token_version=1,
        invite_code=invite_code,
        invited_by_id=None,
        created_at=now,
        updated_at=now,
    )
    profile = UserProfile(
        user_id=uid,
        username=username,
        is_custom_username=True,
        avatar_url="",
        bio="",
        vip_level=0,
        player_level=1,
        player_xp=0,
        creator_level=1,
        creator_xp=0,
        badges=[],
        created_at=now,
        updated_at=now,
    )
    wallet = UserWallet(
        user_id=uid,
        star_coins=star_coins,
        moon_gems=moon_gems,
        version=0,
        created_at=now,
        updated_at=now,
    )
    user.profile = profile
    user.wallet = wallet
    db.add_all([user, profile, wallet])
    return user


# =====================================================================
# 1. CSO 打赏锁序防死锁、防刷经验、90/10 精确分成与幂等重放测试
# =====================================================================


async def test_transfer_tip_locks_wallets_and_profiles_in_ascending_user_id_order() -> None:
    """当 sender_id > recipient_id 时必须按 user_id 升序一次性施加 FOR UPDATE 锁。"""
    db = FakeAsyncSession()
    smaller_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    larger_id = uuid.UUID("ffffffff-ffff-4fff-8fff-ffffffffffff")

    sender = _seed_user(db, user_id=larger_id, email="sender@example.com", star_coins=1000)
    recipient = _seed_user(
        db, user_id=smaller_id, email="creator@example.com", invite_code="NAR-CRTR", star_coins=200
    )

    result = await WalletService.transfer_tip(
        db,
        sender_id=sender.id,
        request=TransferTipRequest(recipient_user_id=recipient.id, currency="star", amount=100),
        idempotency_key="tip-order-check-0001",
    )

    assert result.gross_amount == 100
    assert result.creator_net_amount == 90
    assert result.platform_fee == 10
    assert sender.wallet.star_coins == 900
    assert recipient.wallet.star_coins == 290

    wallet_lock_queries = [
        (sql, params)
        for sql, params in db.executed_sql
        if "FROM user_wallets" in sql and "FOR UPDATE" in sql
    ]
    assert len(wallet_lock_queries) == 1
    wallet_sql, wallet_params = wallet_lock_queries[0]
    assert "ORDER BY user_wallets.user_id ASC" in wallet_sql
    assert list(wallet_params.values()) == [[smaller_id, larger_id]]

    profile_lock_queries = [
        (sql, params)
        for sql, params in db.executed_sql
        if "FROM user_profiles" in sql and "FOR UPDATE" in sql
    ]
    assert len(profile_lock_queries) == 1
    profile_sql, profile_params = profile_lock_queries[0]
    assert "ORDER BY user_profiles.user_id ASC" in profile_sql
    assert list(profile_params.values()) == [[smaller_id, larger_id]]


async def test_transfer_tip_rejects_self_tip_and_sub_minimum_amount() -> None:
    """禁止自赏, 且金额小于 10 币必须被 Pydantic 拦截杜绝 1 币刷经验。"""
    with pytest.raises(ValidationError):
        TransferTipRequest(recipient_user_id=uuid.uuid4(), currency="star", amount=1)
    with pytest.raises(ValidationError):
        TransferTipRequest(recipient_user_id=uuid.uuid4(), currency="star", amount=9)

    db = FakeAsyncSession()
    user = _seed_user(db, star_coins=500)
    with pytest.raises(BadRequestException, match="不能给自己打赏"):
        await WalletService.transfer_tip(
            db,
            sender_id=user.id,
            request=TransferTipRequest(recipient_user_id=user.id, currency="star", amount=50),
            idempotency_key="tip-self-reject-0001",
        )


@pytest.mark.parametrize(
    ("gross", "expected_net", "expected_fee"),
    [
        (10, 9, 1),
        (15, 13, 2),
        (100, 90, 10),
        (999, 899, 100),
    ],
)
async def test_transfer_tip_exact_90_10_split_and_xp_accounting(
    gross: int, expected_net: int, expected_fee: int
) -> None:
    """90/10 整数分成必须严格守恒且平台抽成不低于 10%, 同步更新双方余额、经验与双边不可变流水。"""
    db = FakeAsyncSession()
    sender = _seed_user(db, email="s@example.com", star_coins=2000)
    recipient = _seed_user(db, email="r@example.com", invite_code="NAR-R001", star_coins=100)

    res = await WalletService.transfer_tip(
        db,
        sender_id=sender.id,
        request=TransferTipRequest(
            recipient_user_id=recipient.id, currency="star", amount=gross, note="精彩剧情"
        ),
        idempotency_key=f"tip-split-{gross}-0001",
    )

    assert res.creator_net_amount == expected_net
    assert res.platform_fee == expected_fee
    assert res.creator_net_amount + res.platform_fee == gross
    assert sender.wallet.star_coins == 2000 - gross
    assert recipient.wallet.star_coins == 100 + expected_net
    assert sender.profile.player_xp == res.player_xp_gained > 0
    assert recipient.profile.creator_xp == res.creator_xp_gained > 0
    assert len(db.transactions) == 2
    assert db.transactions[0].tx_type == "tip_send"
    assert db.transactions[0].amount == -gross
    assert db.transactions[1].tx_type == "tip_receive"
    assert db.transactions[1].amount == expected_net
    assert db.transactions[1].related_tx_id == db.transactions[0].id


async def test_transfer_tip_rejects_insufficient_balance_without_mutating_state() -> None:
    """余额不足时必须抛出 InsufficientBalanceException 且双方余额零变动。"""
    db = FakeAsyncSession()
    sender = _seed_user(db, email="poor@example.com", star_coins=30)
    recipient = _seed_user(db, email="rich@example.com", invite_code="NAR-RICH", star_coins=500)

    with pytest.raises(InsufficientBalanceException):
        await WalletService.transfer_tip(
            db,
            sender_id=sender.id,
            request=TransferTipRequest(recipient_user_id=recipient.id, currency="star", amount=50),
            idempotency_key="tip-insuff-0001",
        )

    assert sender.wallet.star_coins == 30
    assert recipient.wallet.star_coins == 500
    assert len(db.transactions) == 0


async def test_idempotency_replay_same_user_and_reject_cross_user() -> None:
    """同用户重放 Idempotency-Key 返回一致结果且不重复扣款; 跨用户复用必须抛 ConflictException。"""
    db = FakeAsyncSession()
    alice = _seed_user(db, email="alice@example.com", invite_code="NAR-A001", star_coins=500)
    bob = _seed_user(db, email="bob@example.com", invite_code="NAR-B001", star_coins=500)
    charlie = _seed_user(db, email="charlie@example.com", invite_code="NAR-C001", star_coins=500)

    req = TransferTipRequest(recipient_user_id=bob.id, currency="star", amount=100)
    first = await WalletService.transfer_tip(
        db, sender_id=alice.id, request=req, idempotency_key="tip-idem-shared-0001"
    )
    replay = await WalletService.transfer_tip(
        db, sender_id=alice.id, request=req, idempotency_key="tip-idem-shared-0001"
    )

    assert replay == first
    assert alice.wallet.star_coins == 400
    assert bob.wallet.star_coins == 590
    assert len(db.transactions) == 2

    # 其他用户 charlie 复用同一幂等键必须被 409 拒绝
    with pytest.raises(ConflictException, match="已被其他用户占用"):
        await WalletService.transfer_tip(
            db,
            sender_id=charlie.id,
            request=TransferTipRequest(recipient_user_id=bob.id, currency="star", amount=100),
            idempotency_key="tip-idem-shared-0001",
        )
    assert charlie.wallet.star_coins == 500


# =====================================================================
# 2. 每日签到连续奖励与三段短事务对话账本测试
# =====================================================================


async def test_daily_checkin_streak_bonus_and_duplicate_guard() -> None:
    """昨日连续第 6 天时, 今日第 7 天签到应获 50+50=100 星元, 同日重复签到被拒且幂等重放安全。"""
    db = FakeAsyncSession()
    user = _seed_user(db, star_coins=100)
    yesterday = datetime.now(UTC).date() - timedelta(days=1)
    db.add(
        DailyCheckin(
            id=uuid.uuid4(),
            user_id=user.id,
            checkin_date=yesterday,
            reward_star_coins=50,
            consecutive_days=6,
            transaction_id=uuid.uuid4(),
            created_at=datetime.now(UTC) - timedelta(days=1),
        )
    )

    day7 = await WalletService.claim_daily_checkin(
        db, user_id=user.id, idempotency_key="checkin-day7-0001"
    )
    assert day7.consecutive_days == 7
    assert day7.is_streak_bonus is True
    assert day7.reward_star_coins == 100
    assert user.wallet.star_coins == 200
    assert user.profile.player_xp == 20

    # 同一幂等键重放应返回相同签到载荷而不重复发奖
    replayed = await WalletService.claim_daily_checkin(
        db, user_id=user.id, idempotency_key="checkin-day7-0001"
    )
    assert replayed == day7
    assert user.wallet.star_coins == 200

    # 同日换新幂等键重复签到应抛 409
    with pytest.raises(ConflictException, match="今日已完成签到"):
        await WalletService.claim_daily_checkin(
            db, user_id=user.id, idempotency_key="checkin-day7-0002"
        )


async def test_chat_three_stage_freeze_settle_and_refund_ledger() -> None:
    """验证三段短事务对话预冻结、按实耗退差与异常全额解冻账本不变量。"""
    db = FakeAsyncSession()
    user = _seed_user(db, star_coins=300)

    # 场景 A: 预冻结 100 -> 实耗 35 -> 退差 65 -> 余额 265
    freeze_a = await WalletService.freeze_for_chat(
        db, user.id, "star", 100, "chat-freeze-run-a", "run-a"
    )
    assert freeze_a.tx_type == "chat_freeze"
    assert freeze_a.amount == -100
    assert user.wallet.star_coins == 200

    settle_a = await WalletService.settle_chat_freeze(
        db, freeze_a.id, 35, "chat-settle-run-a", "正常完成结算"
    )
    assert settle_a is not None
    assert settle_a.tx_type == "chat_refund"
    assert settle_a.amount == 65
    assert settle_a.related_tx_id == freeze_a.id
    assert user.wallet.star_coins == 265

    # 场景 B: 预冻结 80 -> 上游失败全额解冻 80 -> 余额恢复 265
    freeze_b = await WalletService.freeze_for_chat(
        db, user.id, "star", 80, "chat-freeze-run-b", "run-b"
    )
    assert user.wallet.star_coins == 185
    refund_b = await WalletService.refund_chat_freeze(
        db, freeze_b.id, "chat-refund-run-b", "上游超时退回"
    )
    assert refund_b.amount == 80
    assert refund_b.related_tx_id == freeze_b.id
    assert user.wallet.star_coins == 265

    # 重复全额退回必须被拒绝
    with pytest.raises(ConflictException):
        await WalletService.refund_chat_freeze(db, freeze_b.id, "chat-refund-run-b-dup")


# =====================================================================
# 3. 认证领域安全: 注册邀请奖励、Refresh 重放全族吊销与改密递增 token_version
# =====================================================================


async def test_register_user_with_invite_code_grants_both_bonuses() -> None:
    """带邀请码注册应原子给新人发 100 星元注册礼遇并给邀请人发 100 星元邀请奖励。"""
    db = FakeAsyncSession()
    inviter = _seed_user(db, email="inviter@example.com", invite_code="NAR-INVT", star_coins=50)

    token_data = await AuthService.register_user(
        db,
        RegisterRequest(
            email="NewUser@Example.COM",
            password="Password123",
            username="新旅人",
            invite_code="nar-invt",
        ),
    )

    assert token_data.user.email == "newuser@example.com"
    assert token_data.user.star_coins == 100
    assert token_data.user.invite_code.startswith("NAR-")
    assert len(token_data.user.invite_code) == 8
    assert inviter.wallet.star_coins == 150
    assert len(db.refresh_tokens) == 1
    assert db.refresh_tokens[0].token_hash == hash_refresh_token(token_data.refresh_token)
    assert any(log.action == "auth:register" and log.status == "success" for log in db.audit_logs)


async def test_refresh_replay_revokes_entire_token_family_and_commits() -> None:
    """重放已撤销或已替换的 Refresh Token 必须立即吊销同族全部令牌并落盘审计。"""
    db = FakeAsyncSession()
    user = _seed_user(db, email="replay@example.com", star_coins=100)
    family_id = uuid.uuid4()
    now = datetime.now(UTC)

    raw_old = "old-refresh-token-value-for-replay-test-0001"
    raw_active = "active-refresh-token-value-in-same-family-0002"
    old_token = RefreshToken(
        id=uuid.uuid4(),
        subject_id=user.id,
        audience=CLIENT_AUDIENCE,
        family_id=family_id,
        token_hash=hash_refresh_token(raw_old),
        expires_at=now + timedelta(days=7),
        revoked_at=now - timedelta(minutes=5),
        replaced_by_id=uuid.uuid4(),
        created_at=now - timedelta(minutes=10),
    )
    active_sibling = RefreshToken(
        id=uuid.uuid4(),
        subject_id=user.id,
        audience=CLIENT_AUDIENCE,
        family_id=family_id,
        token_hash=hash_refresh_token(raw_active),
        expires_at=now + timedelta(days=7),
        revoked_at=None,
        replaced_by_id=None,
        created_at=now - timedelta(minutes=5),
    )
    db.add_all([old_token, active_sibling])

    with pytest.raises(UnauthorizedException, match="重放"):
        await AuthService.refresh_access_token(
            db, RefreshTokenRequest(refresh_token=raw_old)
        )

    assert active_sibling.revoked_at is not None
    assert db.commit_count == 1
    assert any(
        log.action == "auth:refresh_replay" and log.status == "denied" for log in db.audit_logs
    )


async def test_refresh_normal_rotation_links_replaced_by_in_same_family() -> None:
    """正常刷新令牌应在同一 family_id 内签发新令牌并回填旧令牌 revoked_at 与 replaced_by_id。"""
    db = FakeAsyncSession()
    user = _seed_user(db, email="rotate@example.com", star_coins=200)
    family_id = uuid.uuid4()
    now = datetime.now(UTC)
    raw_current = "valid-refresh-token-for-normal-rotation-0001"
    current = RefreshToken(
        id=uuid.uuid4(),
        subject_id=user.id,
        audience=CLIENT_AUDIENCE,
        family_id=family_id,
        token_hash=hash_refresh_token(raw_current),
        expires_at=now + timedelta(days=7),
        revoked_at=None,
        replaced_by_id=None,
        created_at=now,
    )
    db.add(current)

    rotated = await AuthService.refresh_access_token(
        db, RefreshTokenRequest(refresh_token=raw_current)
    )
    assert rotated.refresh_token != raw_current
    assert current.revoked_at is not None
    assert current.replaced_by_id is not None
    new_row = next(r for r in db.refresh_tokens if r.id == current.replaced_by_id)
    assert new_row.family_id == family_id
    assert new_row.token_hash == hash_refresh_token(rotated.refresh_token)
    assert new_row.revoked_at is None


async def test_change_password_increments_token_version_and_revokes_sessions() -> None:
    """修改密码必须递增 token_version、撤销该用户全部有效 Refresh Token 并吊销当前 jti。"""
    clear_memory_blacklist()
    db = FakeAsyncSession()
    old_hash = await hash_password("OldPass123")
    user = _seed_user(db, email="pwd@example.com", hashed_password=old_hash)
    now = datetime.now(UTC)
    rt = RefreshToken(
        id=uuid.uuid4(),
        subject_id=user.id,
        audience=CLIENT_AUDIENCE,
        family_id=uuid.uuid4(),
        token_hash=hash_refresh_token("active-session-refresh-token-0001"),
        expires_at=now + timedelta(days=10),
        revoked_at=None,
        created_at=now,
    )
    db.add(rt)

    res = await AuthService.change_password(
        db,
        user=user,
        request=ChangePasswordRequest(current_password="OldPass123", new_password="NewPass456"),
        access_jti="jti-change-pwd-0001",
        access_exp=int((now + timedelta(minutes=30)).timestamp()),
    )

    assert res.revoked is True
    assert user.token_version == 2
    assert user.hashed_password != old_hash
    assert rt.revoked_at is not None
    assert await is_jti_revoked("jti-change-pwd-0001") is True
    assert any(
        log.action == "auth:change_password" and log.status == "success" for log in db.audit_logs
    )


async def test_login_failure_persists_failed_audit_log() -> None:
    """登录密码错误时也必须落盘 status='failed' 审计日志并抛出 401。"""
    db = FakeAsyncSession()
    _seed_user(db, email="fail@example.com", hashed_password=await hash_password("CorrectPass1"))

    with pytest.raises(UnauthorizedException):
        await AuthService.login_user(
            db, LoginRequest(email="fail@example.com", password="WrongPassword9")
        )

    assert db.commit_count == 1
    assert any(log.action == "auth:login" and log.status == "failed" for log in db.audit_logs)


async def test_user_service_profile_update_and_invite_summary() -> None:
    """用户资料更新应标记自定义昵称并禁止危险协议头像, 邀请汇总返回精准统计。"""
    with pytest.raises(ValidationError):
        UpdateProfileRequest(avatar_url="javascript:alert(1)")

    db = FakeAsyncSession()
    user = _seed_user(db, email="u@example.com", invite_code="NAR-U001")
    updated = await UserService.update_profile(
        db,
        user.id,
        UpdateProfileRequest(username="星海旅人", bio="测试简介", avatar_url="/media/a.png"),
    )
    assert updated.username == "星海旅人"
    assert updated.is_custom_username is True
    assert updated.bio == "测试简介"

    invitee = _seed_user(db, email="inv2@example.com", invite_code="NAR-U002")
    invitee.invited_by_id = user.id
    db.add(
        WalletTransaction(
            id=uuid.uuid4(),
            user_id=user.id,
            tx_type="invite_reward",
            currency="star",
            amount=100,
            balance_after=600,
            idempotency_key=f"invite_reward:{user.id}:{invitee.id}",
            created_at=datetime.now(UTC),
        )
    )
    summary = await UserService.get_invite_summary(db, user)
    assert summary.invite_code == "NAR-U001"
    assert summary.invited_count == 1
    assert summary.total_reward_star_coins == 100


# =====================================================================
# 4. REST API 路由契约测试 (400 缺幂等头 / 401 未认证与跨端 JWT 隔离)
# =====================================================================


def _build_test_app(fake_db: FakeAsyncSession) -> Any:
    """挂载 C 端 auth/user/wallet 路由至独立 FastAPI 实例并注入内存会话。"""
    test_app = create_application()
    test_app.include_router(auth_router, prefix="/api/v1")
    test_app.include_router(user_router, prefix="/api/v1")
    test_app.include_router(wallet_router, prefix="/api/v1")

    async def _override_db() -> Any:
        yield fake_db

    test_app.dependency_overrides[get_async_db] = _override_db
    return test_app


async def test_api_routes_enforce_auth_and_idempotency_key_envelope() -> None:
    """未认证、跨端 Admin JWT 与缺失 Idempotency-Key 均必须返回规范 401/400 ApiResponse。"""
    clear_memory_blacklist()
    clear_memory_buckets()
    db = FakeAsyncSession()
    alice = _seed_user(db, email="api-alice@example.com", star_coins=500)
    bob = _seed_user(db, email="api-bob@example.com", invite_code="NAR-BOB2", star_coins=100)

    client_token, _jti, _exp = create_client_access_token(alice.id, alice.token_version)
    admin_token, _ajti, _aexp = create_admin_access_token(alice.id, 1)

    test_app = _build_test_app(db)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://testserver"
    ) as client:
        # 1. 未认证访问受保护路由 -> 401 ApiResponse
        unauth = await client.get("/api/v1/users/me")
        assert unauth.status_code == 401
        assert unauth.json()["code"] == int(ErrorCode.UNAUTHORIZED)
        assert unauth.json()["request_id"] is not None

        # 2. 携带后台 Admin JWT 访问 C 端路由 -> 401 双端隔离拦截
        cross_aud = await client.get(
            "/api/v1/users/me", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert cross_aud.status_code == 401
        assert cross_aud.json()["code"] == int(ErrorCode.UNAUTHORIZED)

        # 3. 写资金接口缺失 Idempotency-Key -> 400 ApiResponse
        no_idem = await client.post(
            "/api/v1/wallet/tip",
            headers={"Authorization": f"Bearer {client_token}"},
            json={"recipient_user_id": str(bob.id), "currency": "star", "amount": 50},
        )
        assert no_idem.status_code == 400
        assert no_idem.json()["code"] == int(ErrorCode.BAD_REQUEST)

        # 4. 签到接口携带过短 Idempotency-Key -> 400 ApiResponse
        short_idem = await client.post(
            "/api/v1/wallet/checkin",
            headers={"Authorization": f"Bearer {client_token}", "Idempotency-Key": "short"},
        )
        assert short_idem.status_code == 400
        assert short_idem.json()["code"] == int(ErrorCode.BAD_REQUEST)

        # 5. 合法令牌 + 合法幂等头完成打赏 -> 200 ApiResponse
        ok_tip = await client.post(
            "/api/v1/wallet/tip",
            headers={
                "Authorization": f"Bearer {client_token}",
                "Idempotency-Key": "http-tip-idem-0001",
            },
            json={"recipient_user_id": str(bob.id), "currency": "star", "amount": 100},
        )
        assert ok_tip.status_code == 200
        body = ok_tip.json()
        assert body["code"] == int(ErrorCode.OK)
        assert body["data"]["creator_net_amount"] == 90
        assert body["data"]["platform_fee"] == 10

        # 6. 金额 < 10 -> 422 VALIDATION_ERROR
        bad_amt = await client.post(
            "/api/v1/wallet/tip",
            headers={
                "Authorization": f"Bearer {client_token}",
                "Idempotency-Key": "http-tip-idem-0002",
            },
            json={"recipient_user_id": str(bob.id), "currency": "star", "amount": 5},
        )
        assert bad_amt.status_code == 422
        assert bad_amt.json()["code"] == int(ErrorCode.VALIDATION_ERROR)

        # 7. 正常查询当前用户与登出吊销 jti
        me_resp = await client.get(
            "/api/v1/users/me", headers={"Authorization": f"Bearer {client_token}"}
        )
        assert me_resp.status_code == 200
        assert me_resp.json()["data"]["star_coins"] == 400

        logout_resp = await client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {client_token}"},
            json={},
        )
        assert logout_resp.status_code == 200
        assert logout_resp.json()["data"]["revoked"] is True

        # 登出后原 Access Token 访问受保护接口应被 jti 黑名单拦截返回 401
        after_logout = await client.get(
            "/api/v1/users/me", headers={"Authorization": f"Bearer {client_token}"}
        )
        assert after_logout.status_code == 401
        assert after_logout.json()["code"] == int(ErrorCode.UNAUTHORIZED)
