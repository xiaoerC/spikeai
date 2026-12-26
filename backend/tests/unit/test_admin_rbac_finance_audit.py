"""管理后台认证、动态 RBAC、财务治理、不可篡改审计与种子脚本单元测试。

纯单元隔离测试: 不依赖外部 PostgreSQL / Redis, 覆盖绝对防提权红线、幂等与重复冲正拦截、
动态菜单裁剪、Refresh Token 重放全族吊销、HTTP 403/400 路由守卫与生产种子密码基线。
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport
from sqlalchemy.exc import IntegrityError

from app.api.v1.admin import admin_router
from app.api.v1.admin.audit import router as audit_router
from app.core.database import get_async_db
from app.core.errors import (
    BadRequestException,
    ConflictException,
    ErrorCode,
    ForbiddenException,
    InsufficientBalanceException,
)
from app.core.security import (
    ADMIN_AUDIENCE,
    clear_memory_blacklist,
    create_admin_access_token,
    get_current_admin,
    hash_password,
    hash_refresh_token,
    is_jti_revoked,
)
from app.main import _register_exception_handlers
from app.models.admin import (
    AdminDepartment,
    AdminPermission,
    AdminRole,
    AdminUser,
    AuditLog,
)
from app.models.user import RefreshToken, UserWallet, WalletTransaction
from app.schemas.admin_auth import AdminChangePasswordRequest, AdminRefreshRequest
from app.schemas.admin_finance import AdminFinanceAdjustRequest, AdminFinanceRefundRequest
from app.schemas.admin_rbac import (
    AdminResetPasswordRequest,
    AdminUserCreateRequest,
    AdminUserUpdateRequest,
    DepartmentUpdateRequest,
    RoleCreateRequest,
    RoleUpdateRequest,
)
from app.services import admin_auth_service, admin_finance_service, admin_rbac_service


class _FakeResult:
    """轻量 SQLAlchemy Execute Result 桩对象。"""

    def __init__(
        self,
        *,
        scalar: Any = None,
        scalars: list[Any] | None = None,
        rows: list[Any] | None = None,
    ) -> None:
        self._scalar = scalar
        self._scalars = scalars if scalars is not None else []
        self._rows = rows if rows is not None else []

    def scalar_one_or_none(self) -> Any:
        return self._scalar

    def scalar_one(self) -> Any:
        return self._scalar

    def scalars(self) -> _FakeResult:
        return self

    def all(self) -> list[Any]:
        return self._rows if self._rows else self._scalars


class _FakeAsyncSession:
    """队列驱动的异步会话桩, 用于精确断言审计写入、提交、回滚与 SQL 调用次数。"""

    def __init__(
        self,
        execute_results: list[_FakeResult] | None = None,
        *,
        flush_error: Exception | None = None,
    ) -> None:
        self._queue: list[_FakeResult] = list(execute_results or [])
        self._flush_error = flush_error
        self.added: list[Any] = []
        self.deleted: list[Any] = []
        self.executed_stmts: list[Any] = []
        self.commit_count: int = 0
        self.rollback_count: int = 0
        self.flush_count: int = 0

    async def execute(self, stmt: Any) -> _FakeResult:
        self.executed_stmts.append(stmt)
        if not self._queue:
            return _FakeResult()
        return self._queue.pop(0)

    def add(self, obj: Any) -> None:
        if getattr(obj, "id", None) is None and hasattr(obj, "id"):
            obj.id = uuid.uuid4()
        now = datetime.now(UTC)
        if hasattr(obj, "created_at") and getattr(obj, "created_at", None) is None:
            obj.created_at = now
        if hasattr(obj, "updated_at") and getattr(obj, "updated_at", None) is None:
            obj.updated_at = now
        self.added.append(obj)

    async def delete(self, obj: Any) -> None:
        self.deleted.append(obj)

    async def flush(self) -> None:
        self.flush_count += 1
        if self._flush_error is not None:
            err = self._flush_error
            self._flush_error = None
            raise err

    async def commit(self) -> None:
        self.commit_count += 1

    async def rollback(self) -> None:
        self.rollback_count += 1

    async def refresh(self, _obj: Any) -> None:
        return None


def _make_perm(
    code: str,
    *,
    name: str | None = None,
    resource_type: str = "api",
    parent_id: uuid.UUID | None = None,
    route_path: str = "",
    sort_order: int = 0,
) -> AdminPermission:
    perm = AdminPermission(
        code=code,
        name=name or code,
        resource_type=resource_type,
        parent_id=parent_id,
        route_path=route_path,
        sort_order=sort_order,
        status="active",
    )
    perm.id = uuid.uuid4()
    return perm


def _make_role(
    code: str,
    perms: list[AdminPermission],
    *,
    is_system: bool = False,
    status: str = "active",
) -> AdminRole:
    now = datetime.now(UTC)
    role = AdminRole(
        code=code,
        name=code,
        description="",
        is_system=is_system,
        status=status,
        permissions=perms,
    )
    role.id = uuid.uuid4()
    role.created_at = now
    role.updated_at = now
    return role


def _make_admin(
    username: str,
    *,
    is_super_admin: bool = False,
    roles: list[AdminRole] | None = None,
    status: str = "active",
    token_version: int = 1,
    hashed_password: str | None = None,
) -> AdminUser:
    now = datetime.now(UTC)
    admin = AdminUser(
        username=username,
        email=f"{username}@spikeai.example",
        hashed_password=hashed_password or "$2b$12$placeholder",
        display_name=username,
        avatar_url="",
        department_id=None,
        is_super_admin=is_super_admin,
        status=status,
        token_version=token_version,
        roles=roles or [],
    )
    admin.id = uuid.uuid4()
    admin.department = None
    admin.created_at = now
    admin.updated_at = now
    return admin


def _audit_entries(db: _FakeAsyncSession) -> list[AuditLog]:
    return [obj for obj in db.added if isinstance(obj, AuditLog)]


# ---------------------------------------------------------------------------
# 一、动态 RBAC 绝对防提权与安全红线测试
# ---------------------------------------------------------------------------


async def test_non_super_admin_resetting_super_admin_password_is_forbidden() -> None:
    """非超管试图重置超管密码必抛 ForbiddenException 并持久化 denied 审计日志。"""
    perm_write = _make_perm("admin:rbac:user:write")
    operator = _make_admin("ops_mgr", roles=[_make_role("ops", [perm_write])])
    target_super = _make_admin("root_admin", is_super_admin=True)
    db = _FakeAsyncSession([_FakeResult(scalar=target_super)])

    with pytest.raises(ForbiddenException, match="超级管理员"):
        await admin_rbac_service.reset_admin_password(
            db,  # type: ignore[arg-type]
            operator=operator,
            target_admin_id=target_super.id,
            payload=AdminResetPasswordRequest(new_password="NewStrong123"),
        )

    audits = _audit_entries(db)
    assert len(audits) == 1
    assert audits[0].status == "denied"
    assert audits[0].action == "admin:rbac:user:reset_password"
    assert db.commit_count == 1
    assert target_super.token_version == 1


async def test_non_super_admin_creating_role_with_escalated_permissions_is_forbidden() -> None:
    """非超管创建角色时若包含超出自身范围的权限, 必抛 ForbiddenException 并记 denied 审计。"""
    perm_own = _make_perm("admin:rbac:role:write")
    perm_extra = _make_perm("admin:finance:refund")
    operator = _make_admin("role_mgr", roles=[_make_role("role_mgr_role", [perm_own])])
    db = _FakeAsyncSession([_FakeResult(scalars=[perm_own, perm_extra])])

    with pytest.raises(ForbiddenException, match="超出操作者自身范围"):
        await admin_rbac_service.create_role(
            db,  # type: ignore[arg-type]
            operator=operator,
            payload=RoleCreateRequest(
                code="rogue_role",
                name="越权角色",
                permission_ids=[perm_own.id, perm_extra.id],
            ),
        )

    audits = _audit_entries(db)
    assert len(audits) == 1
    assert audits[0].status == "denied"
    assert audits[0].detail_json["overflow"] == ["admin:finance:refund"]
    assert db.commit_count == 1


async def test_non_super_admin_cannot_touch_super_admin_role_or_assign_escalated_role() -> None:
    """非超管禁止操作 super_admin 角色, 也禁止给管理员分配超出自身权限的角色。"""
    perm_own = _make_perm("admin:rbac:user:write")
    perm_refund = _make_perm("admin:finance:refund")
    operator = _make_admin("sub_admin", roles=[_make_role("sub_role", [perm_own])])

    # 1. 禁止修改 super_admin 角色
    super_role = _make_role("super_admin", [perm_own, perm_refund], is_system=True)
    db_role = _FakeAsyncSession([_FakeResult(scalar=super_role)])
    with pytest.raises(ForbiddenException, match="super_admin"):
        await admin_rbac_service.update_role(
            db_role,  # type: ignore[arg-type]
            operator=operator,
            role_id=super_role.id,
            payload=RoleUpdateRequest(name="篡改超管"),
        )
    assert _audit_entries(db_role)[0].status == "denied"

    # 2. 禁止创建超管账号
    db_super_create = _FakeAsyncSession()
    with pytest.raises(ForbiddenException, match="超级管理员"):
        await admin_rbac_service.create_admin_user(
            db_super_create,  # type: ignore[arg-type]
            operator=operator,
            payload=AdminUserCreateRequest(
                username="evil_super",
                email="evil@spikeai.example",
                password="Password123",
                display_name="Evil",
                is_super_admin=True,
            ),
        )
    assert _audit_entries(db_super_create)[0].status == "denied"

    # 3. 禁止给新管理员分配包含越级权限的角色
    finance_role = _make_role("finance_boss", [perm_refund])
    db_assign = _FakeAsyncSession([_FakeResult(scalars=[finance_role])])
    with pytest.raises(ForbiddenException, match="超出自身权限"):
        await admin_rbac_service.create_admin_user(
            db_assign,  # type: ignore[arg-type]
            operator=operator,
            payload=AdminUserCreateRequest(
                username="new_ops",
                email="newops@spikeai.example",
                password="Password123",
                display_name="New Ops",
                role_ids=[finance_role.id],
            ),
        )
    assert _audit_entries(db_assign)[0].status == "denied"


async def test_delete_system_role_and_self_disable_are_forbidden() -> None:
    """禁止删除系统内置角色, 且禁止管理员禁用自己的账号。"""
    super_op = _make_admin("root", is_super_admin=True)
    builtin_role = _make_role("ops_auditor", [], is_system=True)

    db_del = _FakeAsyncSession([_FakeResult(scalar=builtin_role)])
    with pytest.raises(ForbiddenException, match="系统内置角色禁止删除"):
        await admin_rbac_service.delete_role(
            db_del,  # type: ignore[arg-type]
            operator=super_op,
            role_id=builtin_role.id,
        )
    assert _audit_entries(db_del)[0].status == "denied"
    assert not db_del.deleted

    db_self = _FakeAsyncSession([_FakeResult(scalar=super_op)])
    with pytest.raises(ForbiddenException, match="禁用自己的账号"):
        await admin_rbac_service.update_admin_user(
            db_self,  # type: ignore[arg-type]
            operator=super_op,
            target_admin_id=super_op.id,
            payload=AdminUserUpdateRequest(status="disabled"),
        )
    assert _audit_entries(db_self)[0].status == "denied"
    assert super_op.status == "active"


async def test_role_shrink_and_password_reset_increment_token_version_and_revoke_tokens() -> None:
    """缩减角色或重置密码必须递增目标管理员 token_version 并吊销后台 RefreshToken。"""
    super_op = _make_admin("root", is_super_admin=True)
    p1 = _make_perm("admin:finance:read")
    p2 = _make_perm("admin:finance:adjust")
    r_full = _make_role("full", [p1, p2])
    r_read = _make_role("read", [p1])
    target = _make_admin("worker_admin", roles=[r_full], token_version=2)

    db_shrink = _FakeAsyncSession(
        [
            _FakeResult(scalar=target),
            _FakeResult(scalars=[r_read]),
            _FakeResult(),  # UPDATE refresh_tokens
        ]
    )
    out = await admin_rbac_service.update_admin_user(
        db_shrink,  # type: ignore[arg-type]
        operator=super_op,
        target_admin_id=target.id,
        payload=AdminUserUpdateRequest(role_ids=[r_read.id]),
    )
    assert out.token_version == 3
    assert _audit_entries(db_shrink)[0].detail_json["sessions_revoked"] is True

    db_reset = _FakeAsyncSession([_FakeResult(scalar=target), _FakeResult()])
    updated = await admin_rbac_service.reset_admin_password(
        db_reset,  # type: ignore[arg-type]
        operator=super_op,
        target_admin_id=target.id,
        payload=AdminResetPasswordRequest(new_password="ResetPass999"),
    )
    assert updated.token_version == 4
    assert _audit_entries(db_reset)[0].status == "success"


async def test_department_delete_rejects_children_and_update_rejects_cycle() -> None:
    """部门存在子部门时禁止删除, 修改上级形成环路时必抛 BadRequestException。"""
    op = _make_admin("root", is_super_admin=True)
    root_dept = AdminDepartment(name="HQ", code="HQ", parent_id=None, sort_order=0, status="active")
    root_dept.id = uuid.uuid4()
    child_dept = AdminDepartment(
        name="OPS", code="OPS", parent_id=root_dept.id, sort_order=1, status="active"
    )
    child_dept.id = uuid.uuid4()

    db_del = _FakeAsyncSession([_FakeResult(scalar=root_dept), _FakeResult(scalar=1)])
    with pytest.raises(ConflictException, match="子部门"):
        await admin_rbac_service.delete_department(
            db_del,  # type: ignore[arg-type]
            operator=op,
            department_id=root_dept.id,
        )

    db_cycle = _FakeAsyncSession(
        [
            _FakeResult(scalar=root_dept),
            _FakeResult(scalars=[root_dept, child_dept]),
        ]
    )
    with pytest.raises(BadRequestException, match="循环引用"):
        await admin_rbac_service.update_department(
            db_cycle,  # type: ignore[arg-type]
            operator=op,
            department_id=root_dept.id,
            payload=DepartmentUpdateRequest(parent_id=child_dept.id),
        )


# ---------------------------------------------------------------------------
# 二、后台财务调账与防重复冲正单元测试
# ---------------------------------------------------------------------------


async def test_finance_missing_idempotency_key_raises_bad_request() -> None:
    """后台调账与冲正缺少 Idempotency-Key 必抛 BadRequestException。"""
    op = _make_admin("fin_op", is_super_admin=True)
    db = _FakeAsyncSession()

    with pytest.raises(BadRequestException, match="Idempotency-Key"):
        await admin_finance_service.adjust_user_wallet(
            db,  # type: ignore[arg-type]
            operator=op,
            payload=AdminFinanceAdjustRequest(
                user_id=uuid.uuid4(), currency="star", amount=100, reason="补偿发币"
            ),
            idempotency_key=None,
        )

    with pytest.raises(BadRequestException, match="Idempotency-Key"):
        await admin_finance_service.refund_wallet_transaction(
            db,  # type: ignore[arg-type]
            operator=op,
            payload=AdminFinanceRefundRequest(target_tx_id=uuid.uuid4(), reason="异常扣费冲正"),
            idempotency_key="   ",
        )


async def test_finance_duplicate_refund_raises_conflict_both_precheck_and_db_unique() -> None:
    """重复退款冲正在业务预检与数据库唯一索引冲突两层均必抛 ConflictException。"""
    op = _make_admin("fin_op", is_super_admin=True)
    uid = uuid.uuid4()
    wallet = UserWallet(user_id=uid, star_coins=500, moon_gems=0, version=1)
    orig_tx = WalletTransaction(
        user_id=uid,
        tx_type="chat_freeze",
        currency="star",
        amount=-100,
        balance_after=500,
        idempotency_key="orig-tx-001",
    )
    orig_tx.id = uuid.uuid4()
    existing_refund = WalletTransaction(
        user_id=uid,
        tx_type="admin_refund",
        currency="star",
        amount=100,
        balance_after=600,
        idempotency_key="refund-first",
        related_tx_id=orig_tx.id,
    )
    existing_refund.id = uuid.uuid4()

    # 1. 业务预检命中已有 admin_refund
    db_pre = _FakeAsyncSession(
        [
            _FakeResult(scalar=orig_tx),
            _FakeResult(scalar=wallet),
            _FakeResult(scalar=None),  # idempotency_key 未命中
            _FakeResult(scalar=existing_refund),  # related_tx_id 已被冲正
        ]
    )
    with pytest.raises(ConflictException, match="严禁重复冲正"):
        await admin_finance_service.refund_wallet_transaction(
            db_pre,  # type: ignore[arg-type]
            operator=op,
            payload=AdminFinanceRefundRequest(target_tx_id=orig_tx.id, reason="二次重复退款"),
            idempotency_key="refund-second-key",
        )

    # 2. 并发穿透预检但被数据库 uq_wallet_tx_refund_once 拦截
    integrity_err = IntegrityError("INSERT", {}, Exception("uq_wallet_tx_refund_once"))
    db_race = _FakeAsyncSession(
        [
            _FakeResult(scalar=orig_tx),
            _FakeResult(scalar=wallet),
            _FakeResult(scalar=None),
            _FakeResult(scalar=None),
        ],
        flush_error=integrity_err,
    )
    with pytest.raises(ConflictException, match="并发冲正"):
        await admin_finance_service.refund_wallet_transaction(
            db_race,  # type: ignore[arg-type]
            operator=op,
            payload=AdminFinanceRefundRequest(target_tx_id=orig_tx.id, reason="并发冲正"),
            idempotency_key="refund-race-key",
        )
    assert db_race.rollback_count == 1


async def test_finance_adjust_blocks_negative_balance_and_supports_idempotent_replay() -> None:
    """调账扣减至负余额必抛 InsufficientBalanceException, 相同幂等键返回既有结果。"""
    op = _make_admin("fin_op", is_super_admin=True)
    uid = uuid.uuid4()
    wallet = UserWallet(user_id=uid, star_coins=50, moon_gems=0, version=2)

    db_neg = _FakeAsyncSession([_FakeResult(scalar=wallet), _FakeResult(scalar=None)])
    with pytest.raises(InsufficientBalanceException):
        await admin_finance_service.adjust_user_wallet(
            db_neg,  # type: ignore[arg-type]
            operator=op,
            payload=AdminFinanceAdjustRequest(
                user_id=uid, currency="star", amount=-100, reason="违规追回"
            ),
            idempotency_key="adj-neg-001",
        )

    existing_tx = WalletTransaction(
        user_id=uid,
        tx_type="admin_adjust",
        currency="star",
        amount=200,
        balance_after=250,
        idempotency_key="adj-replay-001",
        description="活动补发",
        metadata_json={},
    )
    existing_tx.id = uuid.uuid4()
    existing_tx.created_at = datetime.now(UTC)

    db_replay = _FakeAsyncSession([_FakeResult(scalar=wallet), _FakeResult(scalar=existing_tx)])
    result = await admin_finance_service.adjust_user_wallet(
        db_replay,  # type: ignore[arg-type]
        operator=op,
        payload=AdminFinanceAdjustRequest(
            user_id=uid, currency="star", amount=200, reason="活动补发"
        ),
        idempotency_key="adj-replay-001",
    )
    assert result.idempotent_replay is True
    assert result.transaction.id == existing_tx.id
    assert db_replay.commit_count == 0


# ---------------------------------------------------------------------------
# 三、认证菜单裁剪、改密吊销与 Refresh 重放全族吊销测试
# ---------------------------------------------------------------------------


async def test_dynamic_menu_tree_prunes_unauthorized_branches() -> None:
    """普通管理员仅能看到已授权功能关联的菜单及其祖先节点, 超管可见全部菜单。"""
    m_rbac = _make_perm("admin:rbac", resource_type="menu", route_path="/rbac", sort_order=10)
    m_users = _make_perm(
        "admin:rbac:users",
        resource_type="menu",
        parent_id=m_rbac.id,
        route_path="/rbac/users",
        sort_order=11,
    )
    api_user_read = _make_perm("admin:rbac:user:read", resource_type="api", parent_id=m_users.id)
    m_fin = _make_perm("admin:finance", resource_type="menu", route_path="/finance", sort_order=20)
    all_perms = [m_rbac, m_users, api_user_read, m_fin]

    normal_admin = _make_admin("viewer", roles=[_make_role("viewer_r", [api_user_read])])
    db_norm = _FakeAsyncSession([_FakeResult(scalars=all_perms)])
    codes, menus = await admin_auth_service.build_admin_permissions_and_menus(
        db_norm,  # type: ignore[arg-type]
        normal_admin,
    )
    assert codes == ["admin:rbac:user:read"]
    assert [m.code for m in menus] == ["admin:rbac"]
    assert [c.code for c in menus[0].children] == ["admin:rbac:users"]

    super_admin = _make_admin("super", is_super_admin=True)
    db_super = _FakeAsyncSession([_FakeResult(scalars=all_perms)])
    super_codes, super_menus = await admin_auth_service.build_admin_permissions_and_menus(
        db_super,  # type: ignore[arg-type]
        super_admin,
    )
    assert len(super_codes) == 4
    assert [m.code for m in super_menus] == ["admin:rbac", "admin:finance"]


async def test_refresh_replay_revokes_entire_token_family_and_change_password_revokes_jti(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """重放已轮换 RefreshToken 必须吊销整族并记审计; 自主改密必须递增 token_version 且拉黑 jti。"""
    clear_memory_blacklist()

    # 1. 重放已撤销的 Admin RefreshToken
    raw_token = "replayed-admin-refresh-token-value-123456"
    family_id = uuid.uuid4()
    replayed_rt = RefreshToken(
        subject_id=uuid.uuid4(),
        audience=ADMIN_AUDIENCE,
        family_id=family_id,
        token_hash=hash_refresh_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(days=7),
        revoked_at=datetime.now(UTC) - timedelta(minutes=5),
    )
    db_replay = _FakeAsyncSession([_FakeResult(scalar=replayed_rt), _FakeResult()])
    with pytest.raises(Exception, match="重放"):
        await admin_auth_service.refresh_admin_tokens(
            db_replay,  # type: ignore[arg-type]
            AdminRefreshRequest(refresh_token=raw_token),
        )
    assert _audit_entries(db_replay)[0].action == "admin:auth:refresh_replay"
    assert _audit_entries(db_replay)[0].status == "denied"
    assert db_replay.commit_count == 1

    # 2. 自主改密吊销 jti 与全部未过期 RefreshToken
    hashed = await hash_password("OldSecret123")
    admin = _make_admin("self_mgr", hashed_password=hashed, token_version=1)
    _tok, jti, exp_dt = create_admin_access_token(admin.id, admin.token_version)

    # 模拟 Redis 不可用走内存黑名单验证
    class _BrokenRedis:
        set = AsyncMock(side_effect=OSError("redis offline"))
        exists = AsyncMock(side_effect=OSError("redis offline"))

    monkeypatch.setattr("app.core.security.get_redis_client", lambda: _BrokenRedis())

    db_pwd = _FakeAsyncSession([_FakeResult()])
    await admin_auth_service.change_admin_password(
        db_pwd,  # type: ignore[arg-type]
        admin=admin,
        payload=AdminChangePasswordRequest(
            old_password="OldSecret123",
            new_password="NewSecret456",
        ),
        access_token_jti=jti,
        access_token_exp=int(exp_dt.timestamp()),
    )
    assert admin.token_version == 2
    assert await is_jti_revoked(jti) is True
    assert _audit_entries(db_pwd)[0].action == "admin:auth:change_password"
    clear_memory_blacklist()


# ---------------------------------------------------------------------------
# 四、HTTP 路由级权限守卫 (403)、缺幂等头 (400)、只读审计与种子基线测试
# ---------------------------------------------------------------------------


def _build_admin_test_app(admin_user: AdminUser, fake_db: _FakeAsyncSession) -> FastAPI:
    test_app = FastAPI()
    _register_exception_handlers(test_app)
    test_app.include_router(admin_router, prefix="/api/v1")

    async def _override_admin() -> AdminUser:
        return admin_user

    async def _override_db() -> AsyncIterator[_FakeAsyncSession]:
        yield fake_db

    test_app.dependency_overrides[get_current_admin] = _override_admin
    test_app.dependency_overrides[get_async_db] = _override_db
    return test_app


async def test_unprivileged_admin_is_rejected_with_http_403_across_endpoints() -> None:
    """无对应权限码的普通管理员访问 RBAC / 财务 / 审计端点必须返回 HTTP 403。"""
    no_perm_admin = _make_admin("guest_admin", is_super_admin=False, roles=[])
    fake_db = _FakeAsyncSession()
    test_app = _build_admin_test_app(no_perm_admin, fake_db)

    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app),
        base_url="http://testserver",
    ) as client:
        resp_roles = await client.get("/api/v1/admin/rbac/roles")
        resp_audit = await client.get("/api/v1/admin/audit/logs")
        resp_adjust = await client.post(
            "/api/v1/admin/finance/adjust",
            headers={"Idempotency-Key": "idem-forbidden-001"},
            json={
                "user_id": str(uuid.uuid4()),
                "currency": "star",
                "amount": 100,
                "reason": "未授权尝试",
            },
        )

    for resp in (resp_roles, resp_audit, resp_adjust):
        assert resp.status_code == 403
        assert resp.json()["code"] == int(ErrorCode.FORBIDDEN)


async def test_finance_http_endpoint_without_idempotency_key_returns_400() -> None:
    """具备调账权限的管理员若不传 Idempotency-Key 头, HTTP 接口必须返回 400 BadRequest。"""
    super_admin = _make_admin("fin_super", is_super_admin=True)
    fake_db = _FakeAsyncSession()
    test_app = _build_admin_test_app(super_admin, fake_db)

    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app),
        base_url="http://testserver",
    ) as client:
        resp = await client.post(
            "/api/v1/admin/finance/adjust",
            json={
                "user_id": str(uuid.uuid4()),
                "currency": "star",
                "amount": 50,
                "reason": "漏传幂等键",
            },
        )

    assert resp.status_code == 400
    assert resp.json()["code"] == int(ErrorCode.BAD_REQUEST)


def test_audit_router_is_strictly_read_only() -> None:
    """审计路由严禁暴露任何 POST / PUT / PATCH / DELETE 写方法。"""
    methods: set[str] = set()
    for route in audit_router.routes:
        route_methods = getattr(route, "methods", None)
        if route_methods:
            methods.update(route_methods)
    assert methods == {"GET"}


def test_seed_init_enforces_production_password_and_generates_strong_dev_password(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """生产环境缺 SEED_SUPERADMIN_PASSWORD 必报错; 开发环境自动生成强密码且无硬编码。"""
    import importlib.util
    import sys
    from pathlib import Path

    seed_path = Path(__file__).resolve().parents[2] / "scripts" / "seed_init.py"
    spec = importlib.util.spec_from_file_location("spikeai_seed_init", seed_path)
    assert spec is not None and spec.loader is not None
    seed_mod = importlib.util.module_from_spec(spec)
    sys.modules["spikeai_seed_init"] = seed_mod
    spec.loader.exec_module(seed_mod)

    monkeypatch.delenv("SEED_SUPERADMIN_PASSWORD", raising=False)
    with pytest.raises(RuntimeError, match="SEED_SUPERADMIN_PASSWORD"):
        seed_mod._resolve_superadmin_password("production")

    dev_pwd, generated = seed_mod._resolve_superadmin_password("development")
    assert generated is True
    assert len(dev_pwd) >= 16
    assert any(ch.isalpha() for ch in dev_pwd)
    assert any(ch.isdigit() for ch in dev_pwd)
