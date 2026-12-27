"""核心安全底座单元测试: MultiFernet 加密、PyJWT 双端隔离、异步密码哈希、RBAC 与审计脱敏。"""

from __future__ import annotations

import base64
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any
from unittest.mock import AsyncMock, MagicMock

import httpx
import jwt
import pytest
from cryptography.fernet import Fernet
from fastapi import Depends, FastAPI
from fastapi.security import HTTPAuthorizationCredentials
from httpx import ASGITransport
from redis.exceptions import ConnectionError as RedisConnectionError
from starlette.requests import Request

from app.config import Settings
from app.core import audit, crypto, security
from app.core.database import get_async_db
from app.core.errors import (
    AppException,
    BadRequestException,
    ForbiddenException,
    ServiceUnavailableException,
    UnauthorizedException,
)
from app.models.admin import AdminPermission, AdminRole, AdminUser, AuditLog
from app.models.user import User, UserProfile, UserWallet


def _make_settings(**overrides: Any) -> Settings:
    """构造测试隔离配置实例。"""
    key1 = base64.urlsafe_b64encode(b"A" * 32).decode("ascii")
    payload: dict[str, Any] = {
        "APP_ENV": "test",
        "DEBUG": False,
        "ALLOW_FAKE_IP_PROXY_DNS": False,
        "CORS_ORIGINS": "http://127.0.0.1:5173",
        "JWT_CLIENT_SECRET": "unit-test-client-signing-material-minimum-32-chars",
        "JWT_ADMIN_SECRET": "unit-test-admin-signing-material-minimum-32-chars",
        "SPIKEAI_FERNET_KEYS": key1,
    }
    payload.update(overrides)
    return Settings.model_validate(payload)


def _mock_db_with_scalar(result_obj: Any) -> AsyncMock:
    """构造返回指定 scalar_one_or_none 结果的异步数据库会话替身。"""
    execute_result = MagicMock()
    execute_result.scalar_one_or_none.return_value = result_obj
    db = AsyncMock()
    db.execute.return_value = execute_result
    db.add = MagicMock()
    return db


def _make_request(
    *,
    headers: dict[str, str] | None = None,
    client_host: str | None = "198.51.100.7",
    state_request_id: str | None = None,
) -> Request:
    """构造 Starlette Request 测试对象。"""
    raw_headers = [
        (k.lower().encode("latin-1"), v.encode("latin-1"))
        for k, v in (headers or {}).items()
    ]
    scope: dict[str, Any] = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/test",
        "headers": raw_headers,
        "client": (client_host, 50000) if client_host is not None else None,
        "state": {},
    }
    request = Request(scope)
    if state_request_id is not None:
        request.state.request_id = state_request_id
    return request


# ---------------------------------------------------------------------------
# 1. app.core.crypto
# ---------------------------------------------------------------------------


def test_crypto_encrypt_decrypt_roundtrip_and_zero_downtime_rotation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """MultiFernet 应支持加解密往返及零停机密钥轮换。"""
    old_key = Fernet.generate_key().decode("ascii")
    new_key = Fernet.generate_key().decode("ascii")
    settings_box = {"current": _make_settings(SPIKEAI_FERNET_KEYS=old_key)}
    monkeypatch.setattr(crypto, "get_settings", lambda: settings_box["current"])

    plaintext = "provider-key-中文测试-9f8e7d6c5b4a"
    old_cipher = crypto.encrypt_secret(plaintext)
    assert old_cipher != plaintext
    assert crypto.decrypt_secret(old_cipher) == plaintext

    # 阶段 A: 新键前置、旧键保留, 旧密文可正常解密并轮换至新键
    settings_box["current"] = _make_settings(SPIKEAI_FERNET_KEYS=f"{new_key},{old_key}")
    assert crypto.decrypt_secret(old_cipher) == plaintext
    rotated_cipher = crypto.rotate_secret(old_cipher)
    assert rotated_cipher != old_cipher
    assert crypto.decrypt_secret(rotated_cipher) == plaintext

    # 阶段 B: 下线旧键后, 旧密文失败而轮换后的密文仍可正常解密
    settings_box["current"] = _make_settings(SPIKEAI_FERNET_KEYS=new_key)
    assert crypto.decrypt_secret(rotated_cipher) == plaintext
    with pytest.raises(BadRequestException):
        crypto.decrypt_secret(old_cipher)


def test_crypto_decrypt_and_rotate_reject_invalid_inputs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """解密或轮换空串、篡改密文与非法密钥配置均须显式抛错。"""
    valid_key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(
        crypto,
        "get_settings",
        lambda: _make_settings(SPIKEAI_FERNET_KEYS=valid_key),
    )

    with pytest.raises(BadRequestException):
        crypto.decrypt_secret("")
    with pytest.raises(BadRequestException):
        crypto.decrypt_secret("not-a-valid-fernet-token")
    with pytest.raises(BadRequestException):
        crypto.decrypt_secret("非ASCII密文")
    with pytest.raises(BadRequestException):
        crypto.rotate_secret("")
    with pytest.raises(BadRequestException):
        crypto.rotate_secret("invalid-cipher")

    monkeypatch.setattr(crypto, "get_settings", lambda: _make_settings(SPIKEAI_FERNET_KEYS=""))
    with pytest.raises(ServiceUnavailableException):
        crypto.get_multi_fernet()

    invalid_fernet_value = "invalid-base64-key"
    monkeypatch.setattr(
        crypto,
        "get_settings",
        lambda: _make_settings(SPIKEAI_FERNET_KEYS=invalid_fernet_value),
    )
    with pytest.raises(ServiceUnavailableException):
        crypto.get_multi_fernet()


@pytest.mark.parametrize(
    ("raw", "prefix", "suffix", "expected"),
    [
        ("", 4, 4, ""),
        ("short", 4, 4, "****"),
        ("12345678", 4, 4, "****"),
        ("abcdefgh12345678", 4, 4, "abcd****5678"),
        ("abcdefgh12345678", 3, 0, "abc****"),
        ("abcdefgh12345678", 0, 4, "****5678"),
    ],
)
def test_crypto_mask_secret_edge_cases(
    raw: str,
    prefix: int,
    suffix: int,
    expected: str,
) -> None:
    """脱敏掩码应保留指定前后缀且永不泄漏短密钥全文。"""
    assert crypto.mask_secret(raw, visible_prefix=prefix, visible_suffix=suffix) == expected


# ---------------------------------------------------------------------------
# 2. app.core.security - Password & JWT & Blacklist
# ---------------------------------------------------------------------------


async def test_password_hashing_and_verification() -> None:
    """异步 Bcrypt 哈希应正确匹配, 非法哈希或超长口令不触发 500。"""
    hashed = await security.hash_password("NaroSecurePass!2026")
    assert hashed.startswith("$2")
    assert await security.verify_password("NaroSecurePass!2026", hashed) is True
    assert await security.verify_password("WrongPassword", hashed) is False
    assert await security.verify_password("any", "not-a-valid-bcrypt-hash") is False
    assert await security.verify_password("", hashed) is False
    assert await security.verify_password("a" * 100, hashed) is False

    with pytest.raises(BadRequestException):
        await security.hash_password("")
    with pytest.raises(BadRequestException):
        await security.hash_password("x" * 73)


def test_jwt_dual_audience_isolation_and_expiration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """C 端与后台 JWT 必须密钥与 aud 双重隔离, 过期/篡改令牌一律 401。"""
    settings = _make_settings()
    monkeypatch.setattr(security, "get_settings", lambda: settings)

    user_id = uuid.uuid4()
    admin_id = uuid.uuid4()

    client_token, client_jti, client_exp = security.create_client_access_token(user_id, 2)
    admin_token, admin_jti, admin_exp = security.create_admin_access_token(admin_id, 3)

    assert client_exp > datetime.now(UTC)
    assert admin_exp > datetime.now(UTC)

    c_payload = security.decode_client_access_token(client_token)
    assert c_payload.sub == user_id
    assert c_payload.aud == security.CLIENT_AUDIENCE
    assert c_payload.tv == 2
    assert c_payload.jti == client_jti

    a_payload = security.decode_admin_access_token(admin_token)
    assert a_payload.sub == admin_id
    assert a_payload.aud == security.ADMIN_AUDIENCE
    assert a_payload.tv == 3
    assert a_payload.jti == admin_jti

    # 跨端重放拦截
    with pytest.raises(UnauthorizedException):
        security.decode_admin_access_token(client_token)
    with pytest.raises(UnauthorizedException):
        security.decode_client_access_token(admin_token)

    # 即使在非生产环境密钥相同, aud 强校验仍须阻断跨端令牌
    same_secret = "shared-dev-only-secret-at-least-32-characters-long"
    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: _make_settings(
            JWT_CLIENT_SECRET=same_secret,
            JWT_ADMIN_SECRET=same_secret,
        ),
    )
    dev_client_token, _, _ = security.create_client_access_token(user_id, 1)
    with pytest.raises(UnauthorizedException):
        security.decode_admin_access_token(dev_client_token)

    # 过期令牌拦截
    expired_token, _, _ = security.create_client_access_token(
        user_id,
        1,
        expires_delta=timedelta(seconds=-5),
    )
    with pytest.raises(UnauthorizedException):
        security.decode_client_access_token(expired_token)

    # alg=none 与缺字段伪造拦截
    unsigned_token = jwt.encode(
        {"sub": str(user_id), "aud": security.CLIENT_AUDIENCE, "tv": 1, "jti": "x"},
        "",
        algorithm="none",
    )
    with pytest.raises(UnauthorizedException):
        security.decode_client_access_token(unsigned_token)


def test_generate_and_hash_refresh_token() -> None:
    """Refresh Token 应生成高熵随机原文与 64 位 SHA-256 摘要。"""
    raw1, digest1 = security.generate_refresh_token()
    raw2, digest2 = security.generate_refresh_token()

    assert raw1 != raw2
    assert len(raw1) >= 48
    assert len(digest1) == 64
    assert digest1 == security.hash_refresh_token(raw1)
    assert digest1 != digest2


async def test_jti_blacklist_redis_memory_fallback_and_production_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """令牌黑名单在 Redis 故障时: 非生产降级内存表, 生产环境强制 fail-closed。"""
    security.clear_memory_blacklist()
    monkeypatch.setattr(security, "get_settings", lambda: _make_settings(APP_ENV="development"))

    # 1. 正常 Redis 路径
    fake_redis = AsyncMock()
    stored: dict[str, str] = {}

    async def _fake_set(key: str, val: str, ex: int | None = None) -> bool:
        stored[key] = val
        return True

    async def _fake_exists(key: str) -> int:
        return 1 if key in stored else 0

    fake_redis.set.side_effect = _fake_set
    fake_redis.exists.side_effect = _fake_exists
    monkeypatch.setattr(security, "get_redis_client", lambda: fake_redis)

    await security.revoke_jti("jti-redis-1", 60)
    assert await security.is_jti_revoked("jti-redis-1") is True
    assert await security.is_jti_revoked("jti-unknown") is False

    # 2. Redis 不可用时, 非生产环境写入本进程内存表并立即吊销
    broken_redis = AsyncMock()
    broken_redis.set.side_effect = RedisConnectionError("redis down")
    broken_redis.exists.side_effect = RedisConnectionError("redis down")
    monkeypatch.setattr(security, "get_redis_client", lambda: broken_redis)

    await security.revoke_jti("jti-mem-1", 60)
    assert await security.is_jti_revoked("jti-mem-1") is True
    assert await security.is_jti_revoked("jti-not-in-mem") is False

    # 3. 生产环境 Redis 故障时必须 fail-closed 抛出 ServiceUnavailableException
    prod_client_key = "prod-client-jwt-signing-secret-key-at-least-32-chars"
    prod_admin_key = "prod-admin-jwt-signing-secret-key-at-least-32-chars"
    prod_settings = _make_settings(
        APP_ENV="production",
        DEBUG=False,
        CORS_ORIGINS="https://app.spikeai.example",
        JWT_CLIENT_SECRET=prod_client_key,
        JWT_ADMIN_SECRET=prod_admin_key,
        SPIKEAI_FERNET_KEYS=Fernet.generate_key().decode("ascii"),
    )
    monkeypatch.setattr(security, "get_settings", lambda: prod_settings)

    with pytest.raises(ServiceUnavailableException):
        await security.is_jti_revoked("jti-prod-check")

    security.clear_memory_blacklist()


# ---------------------------------------------------------------------------
# 3. app.core.security - FastAPI Auth & RBAC Dependencies
# ---------------------------------------------------------------------------


def _build_user_entity(*, status: str = "active", token_version: int = 1) -> User:
    user_id = uuid.uuid4()
    user = User(
        id=user_id,
        email="alice@example.com",
        hashed_password="$2b$12$dummyhashedvalue",
        status=status,
        token_version=token_version,
        invite_code="INVITE01",
    )
    user.profile = UserProfile(user_id=user_id, username="Alice")
    user.wallet = UserWallet(user_id=user_id, star_coins=100, moon_gems=20)
    return user


def _build_admin_entity(
    *,
    is_super_admin: bool = False,
    status: str = "active",
    token_version: int = 1,
    role_specs: list[tuple[str, list[tuple[str, str]]]] | None = None,
) -> AdminUser:
    roles: list[AdminRole] = []
    for idx, (role_status, perms) in enumerate(role_specs or []):
        role = AdminRole(
            id=uuid.uuid4(),
            code=f"role_{idx}",
            name=f"Role {idx}",
            status=role_status,
        )
        role.permissions = [
            AdminPermission(
                id=uuid.uuid4(),
                code=perm_code,
                name=perm_code,
                resource_type="api",
                status=perm_status,
            )
            for perm_code, perm_status in perms
        ]
        roles.append(role)

    admin = AdminUser(
        id=uuid.uuid4(),
        username="ops_admin",
        email="ops@example.com",
        hashed_password="$2b$12$dummyhashedvalue",
        display_name="Ops Admin",
        is_super_admin=is_super_admin,
        status=status,
        token_version=token_version,
    )
    admin.roles = roles
    return admin


async def test_get_current_and_optional_user_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    """C 端依赖应验证 Bearer 令牌、黑名单、用户状态与 token_version。"""
    settings = _make_settings()
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    monkeypatch.setattr(security, "is_jti_revoked", AsyncMock(return_value=False))

    user = _build_user_entity(status="active", token_version=2)
    token, _, _ = security.create_client_access_token(user.id, 2)
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    db = _mock_db_with_scalar(user)

    resolved = await security.get_current_user(auth=creds, db=db)
    assert resolved.id == user.id
    assert await security.get_optional_user(auth=None, db=db) is None
    assert (await security.get_optional_user(auth=creds, db=db)) is user

    # 缺少凭证 -> 401
    with pytest.raises(UnauthorizedException):
        await security.get_current_user(auth=None, db=db)

    # token_version 不匹配 -> 401
    stale_token, _, _ = security.create_client_access_token(user.id, 1)
    stale_creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=stale_token)
    with pytest.raises(UnauthorizedException):
        await security.get_current_user(auth=stale_creds, db=db)

    # 禁用用户 -> 401
    disabled_db = _mock_db_with_scalar(_build_user_entity(status="disabled", token_version=2))
    with pytest.raises(UnauthorizedException):
        await security.get_current_user(auth=creds, db=disabled_db)

    # 已吊销 jti -> 401
    monkeypatch.setattr(security, "is_jti_revoked", AsyncMock(return_value=True))
    with pytest.raises(UnauthorizedException):
        await security.get_current_user(auth=creds, db=db)


async def test_admin_rbac_guards_and_fastapi_integration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """后台依赖与 RBAC 守卫应精确过滤失活角色/权限并在 FastAPI 路由中生效。"""
    settings = _make_settings()
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    monkeypatch.setattr(security, "is_jti_revoked", AsyncMock(return_value=False))

    admin = _build_admin_entity(
        is_super_admin=False,
        role_specs=[
            (
                "active",
                [
                    ("admin:users:read", "active"),
                    ("admin:finance:refund", "disabled"),
                ],
            ),
            (
                "disabled",
                [("admin:channels:write", "active")],
            ),
        ],
    )
    assert security.collect_admin_permission_codes(admin) == {"admin:users:read"}

    super_admin = _build_admin_entity(is_super_admin=True)

    # 挂载迷你 FastAPI 应用验证 Depends 注入与异常语义
    mini_app = FastAPI()

    @mini_app.exception_handler(AppException)
    async def _handle_app_exc(_req: Request, exc: AppException) -> Any:
        from fastapi.responses import JSONResponse

        return JSONResponse(status_code=exc.status_code, content={"message": exc.message})

    state_box: dict[str, Any] = {"db_obj": admin}

    async def _override_db() -> Any:
        yield _mock_db_with_scalar(state_box["db_obj"])

    mini_app.dependency_overrides[get_async_db] = _override_db

    @mini_app.get("/any-perm")
    async def _any_perm(
        current: Annotated[
            AdminUser,
            Depends(security.RequirePermission("admin:users:read", "admin:channels:write")),
        ],
    ) -> dict[str, str]:
        return {"username": current.username}

    @mini_app.get("/all-perm")
    async def _all_perm(
        current: Annotated[
            AdminUser,
            Depends(
                security.RequirePermission(
                    "admin:users:read",
                    "admin:finance:refund",
                    require_all=True,
                )
            ),
        ],
    ) -> dict[str, str]:
        return {"username": current.username}

    @mini_app.get("/super-only")
    async def _super_only(
        current: Annotated[AdminUser, Depends(security.require_super_admin)],
    ) -> dict[str, str]:
        return {"username": current.username}

    admin_token, _, _ = security.create_admin_access_token(admin.id, admin.token_version)
    super_token, _, _ = security.create_admin_access_token(
        super_admin.id,
        super_admin.token_version,
    )

    transport = ASGITransport(app=mini_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 命中任一有效权限 -> 200
        resp_any = await client.get("/any-perm", headers={"Authorization": f"Bearer {admin_token}"})
        assert resp_any.status_code == 200

        # require_all 且其中一项权限为 disabled -> 403
        resp_all = await client.get("/all-perm", headers={"Authorization": f"Bearer {admin_token}"})
        assert resp_all.status_code == 403

        # 普通管理员调用超管接口 -> 403
        resp_super_denied = await client.get(
            "/super-only",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert resp_super_denied.status_code == 403

        # 超级管理员全部放行 -> 200
        state_box["db_obj"] = super_admin
        resp_super_all = await client.get(
            "/all-perm",
            headers={"Authorization": f"Bearer {super_token}"},
        )
        resp_super_ok = await client.get(
            "/super-only",
            headers={"Authorization": f"Bearer {super_token}"},
        )
        assert resp_super_all.status_code == 200
        assert resp_super_ok.status_code == 200

    # 直接调用校验异常类型
    with pytest.raises(ForbiddenException):
        await security.require_super_admin(current_admin=admin)


# ---------------------------------------------------------------------------
# 4. app.core.audit
# ---------------------------------------------------------------------------


def test_audit_sanitize_detail_recursive_and_non_mutating() -> None:
    """审计详情脱敏应递归覆盖全部敏感键名且不修改原始字典。"""
    sample_id = uuid.uuid4()
    raw: dict[str, Any] = {
        "username": "alice",
        "password": "plain-password",
        "nested": {
            "client_secret": "s3cr3t",
            "Authorization": "Bearer abc",
            "X-Api-Key": "k-123",
            "safe_count": 3,
        },
        "items": [
            {"refresh_token": "rt-123", "cookie": "sid=abc", "id": sample_id},
            {"amount": Decimal("12.50")},
        ],
    }

    sanitized = audit.sanitize_audit_detail(raw)

    assert sanitized["username"] == "alice"
    assert sanitized["password"] == "[REDACTED]"
    assert sanitized["nested"]["client_secret"] == "[REDACTED]"
    assert sanitized["nested"]["Authorization"] == "[REDACTED]"
    assert sanitized["nested"]["X-Api-Key"] == "[REDACTED]"
    assert sanitized["nested"]["safe_count"] == 3
    assert sanitized["items"][0]["refresh_token"] == "[REDACTED]"
    assert sanitized["items"][0]["cookie"] == "[REDACTED]"
    assert sanitized["items"][0]["id"] == str(sample_id)
    assert sanitized["items"][1]["amount"] == "12.50"

    # 原字典保持不变
    assert raw["password"] == "plain-password"
    assert raw["nested"]["client_secret"] == "s3cr3t"


async def test_record_audit_log_flushes_without_committing() -> None:
    """record_audit_log 应提取请求上下文、脱敏详情、执行 flush 且严禁私自 commit。"""
    db = AsyncMock()
    db.add = MagicMock()
    actor_id = uuid.uuid4()
    req = _make_request(
        headers={
            "X-Forwarded-For": "203.0.113.45, 10.0.0.1",
            "User-Agent": "SpikeAI-Test/2.0",
            "X-Request-ID": "hdr-req-id",
        },
        state_request_id="state-req-999",
    )

    entry = await audit.record_audit_log(
        db,
        actor_type="admin",
        actor_id=actor_id,
        actor_name="super_admin",
        action="admin:channel:update",
        resource_type="llm_channel",
        resource_id="ch-01",
        status="success",
        detail={"api_key": "raw-channel-key", "model": "deepseek-chat"},
        request=req,
    )

    assert isinstance(entry, AuditLog)
    assert entry.actor_type == "admin"
    assert entry.actor_id == actor_id
    assert entry.ip_address == "203.0.113.45"
    assert entry.user_agent == "SpikeAI-Test/2.0"
    assert entry.request_id == "state-req-999"
    assert entry.detail_json == {"api_key": "[REDACTED]", "model": "deepseek-chat"}

    db.add.assert_called_once_with(entry)
    db.flush.assert_awaited_once()
    db.commit.assert_not_awaited()

    assert audit.extract_client_ip(None) == ""
    assert audit.extract_user_agent(None) == ""
    assert audit.extract_request_id(None) == ""
