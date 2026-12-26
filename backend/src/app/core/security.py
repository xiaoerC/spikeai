"""双端物理隔离 JWT 认证、异步密码哈希、令牌黑名单与动态 RBAC 守卫。

C 端使用 ``JWT_CLIENT_SECRET`` + ``aud="spikeai:client"``,
管理后台使用 ``JWT_ADMIN_SECRET`` + ``aud="spikeai:admin"``,
签发与验签路径完全隔离, 并联动 ``token_version`` 与 Redis 吊销名单。

Usage:
    from fastapi import Depends
    from app.core.security import RequirePermission, get_current_user

    async def handler(user: User = Depends(get_current_user)) -> None: ...
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import secrets
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Final, Literal

import bcrypt
import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, ValidationError
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.core.database import get_async_db
from app.core.errors import (
    BadRequestException,
    ForbiddenException,
    ServiceUnavailableException,
    UnauthorizedException,
)
from app.core.redis import get_redis_client
from app.models.admin import AdminRole, AdminUser
from app.models.user import User

logger = logging.getLogger(__name__)

CLIENT_AUDIENCE: Final[Literal["spikeai:client"]] = "spikeai:client"
ADMIN_AUDIENCE: Final[Literal["spikeai:admin"]] = "spikeai:admin"

_BCRYPT_MAX_PASSWORD_BYTES: Final[int] = 72
_BLACKLIST_KEY_PREFIX: Final[str] = "token_blacklist:"
_REQUIRED_JWT_CLAIMS: Final[list[str]] = ["sub", "aud", "tv", "jti", "iat", "exp"]

http_bearer = HTTPBearer(auto_error=False)

_memory_blacklist: dict[str, float] = {}


class TokenPayload(BaseModel):
    """标准双端 Access Token 载荷模型。"""

    sub: uuid.UUID = Field(description="主体 UUID (用户 ID 或管理员 ID)")
    aud: Literal["spikeai:client", "spikeai:admin"] = Field(description="令牌受众隔离标识")
    tv: int = Field(ge=1, description="令牌版本号, 用于改密或禁用时全端即时吊销")
    jti: str = Field(min_length=1, description="令牌唯一 ID, 用于黑名单吊销")
    iat: int = Field(description="签发时间 Unix 时间戳 (秒)")
    exp: int = Field(description="过期时间 Unix 时间戳 (秒)")


def _hash_password_sync(password: str) -> str:
    """同步执行 Bcrypt 密码哈希, 供线程池卸载调用。"""
    encoded = password.encode("utf-8")
    if not encoded or len(encoded) > _BCRYPT_MAX_PASSWORD_BYTES:
        raise BadRequestException("密码长度必须在 1 至 72 字节之间")
    return bcrypt.hashpw(encoded, bcrypt.gensalt()).decode("utf-8")


def _verify_password_sync(plain_password: str, hashed_password: str) -> bool:
    """同步校验 Bcrypt 哈希, 非法盐值或超长密码安全返回 ``False``。"""
    if not plain_password or not hashed_password:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8"),
        )
    except (ValueError, TypeError):
        return False


async def hash_password(password: str) -> str:
    """在独立工作线程执行 Bcrypt 哈希, 避免阻塞异步事件循环。"""
    return await asyncio.to_thread(_hash_password_sync, password)


async def verify_password(plain_password: str, hashed_password: str) -> bool:
    """在独立工作线程校验密码与 Bcrypt 哈希是否匹配。"""
    return await asyncio.to_thread(_verify_password_sync, plain_password, hashed_password)


def _create_access_token(
    *,
    subject_id: uuid.UUID,
    token_version: int,
    audience: Literal["spikeai:client", "spikeai:admin"],
    secret: str,
    expires_delta: timedelta | None = None,
) -> tuple[str, str, datetime]:
    """签发指定受众与密钥的 Access Token, 返回 ``(token, jti, expires_at)``。"""
    settings = get_settings()
    now = datetime.now(UTC)
    delta = (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    expires_at = now + delta
    jti = uuid.uuid4().hex
    payload = {
        "sub": str(subject_id),
        "aud": audience,
        "tv": token_version,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, secret, algorithm=settings.JWT_ALGORITHM)
    return token, jti, expires_at


def _decode_access_token(
    token: str,
    *,
    expected_audience: Literal["spikeai:client", "spikeai:admin"],
    secret: str,
) -> TokenPayload:
    """验签并强校验受众与必填声明, 任一校验失败均抛出 ``UnauthorizedException``。"""
    if not token:
        raise UnauthorizedException("访问令牌不能为空")

    settings = get_settings()
    try:
        decoded = jwt.decode(
            token,
            secret,
            algorithms=[settings.JWT_ALGORITHM],
            audience=expected_audience,
            options={"require": _REQUIRED_JWT_CLAIMS},
        )
        payload = TokenPayload.model_validate(decoded)
    except (jwt.PyJWTError, ValidationError, ValueError, TypeError) as exc:
        raise UnauthorizedException("访问令牌无效或已过期") from exc

    if payload.aud != expected_audience:
        raise UnauthorizedException("访问令牌受众不匹配")
    return payload


def create_client_access_token(
    user_id: uuid.UUID,
    token_version: int,
    *,
    expires_delta: timedelta | None = None,
) -> tuple[str, str, datetime]:
    """使用 ``JWT_CLIENT_SECRET`` 签发 C 端用户 Access Token。"""
    settings = get_settings()
    return _create_access_token(
        subject_id=user_id,
        token_version=token_version,
        audience=CLIENT_AUDIENCE,
        secret=settings.JWT_CLIENT_SECRET,
        expires_delta=expires_delta,
    )


def create_admin_access_token(
    admin_id: uuid.UUID,
    token_version: int,
    *,
    expires_delta: timedelta | None = None,
) -> tuple[str, str, datetime]:
    """使用 ``JWT_ADMIN_SECRET`` 签发管理后台 Access Token。"""
    settings = get_settings()
    return _create_access_token(
        subject_id=admin_id,
        token_version=token_version,
        audience=ADMIN_AUDIENCE,
        secret=settings.JWT_ADMIN_SECRET,
        expires_delta=expires_delta,
    )


def decode_client_access_token(token: str) -> TokenPayload:
    """使用 ``JWT_CLIENT_SECRET`` 与 ``spikeai:client`` 受众验签 C 端令牌。"""
    settings = get_settings()
    return _decode_access_token(
        token,
        expected_audience=CLIENT_AUDIENCE,
        secret=settings.JWT_CLIENT_SECRET,
    )


def decode_admin_access_token(token: str) -> TokenPayload:
    """使用 ``JWT_ADMIN_SECRET`` 与 ``spikeai:admin`` 受众验签后台令牌。"""
    settings = get_settings()
    return _decode_access_token(
        token,
        expected_audience=ADMIN_AUDIENCE,
        secret=settings.JWT_ADMIN_SECRET,
    )


def hash_refresh_token(raw_token: str) -> str:
    """计算 Refresh Token 原文的 SHA-256 十六进制摘要用于安全落库。"""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_refresh_token() -> tuple[str, str]:
    """生成高熵随机 Refresh Token 原文及其 SHA-256 摘要二元组。"""
    raw_token = secrets.token_urlsafe(48)
    return raw_token, hash_refresh_token(raw_token)


def clear_memory_blacklist() -> None:
    """清空进程内令牌黑名单降级缓存 (用于单元测试隔离)。"""
    _memory_blacklist.clear()


def _prune_memory_blacklist(now: float) -> None:
    """清理内存黑名单中已过期的 ``jti`` 条目。"""
    expired = [jti for jti, exp_at in _memory_blacklist.items() if exp_at <= now]
    for jti in expired:
        _memory_blacklist.pop(jti, None)


async def revoke_jti(jti: str, ttl_seconds: int) -> None:
    """将指定 ``jti`` 写入令牌吊销黑名单; Redis 不可用时降级写入本进程内存表。"""
    if not jti or ttl_seconds <= 0:
        return

    redis_key = f"{_BLACKLIST_KEY_PREFIX}{jti}"
    try:
        client = get_redis_client()
        await client.set(redis_key, "1", ex=ttl_seconds)
    except (RedisError, OSError, TimeoutError) as exc:
        logger.warning(
            "Redis 不可用, 令牌吊销降级写入本进程内存黑名单: jti=%s err=%s",
            jti,
            exc,
        )
        now = time.monotonic()
        _prune_memory_blacklist(now)
        _memory_blacklist[jti] = now + float(ttl_seconds)


async def is_jti_revoked(jti: str) -> bool:
    """校验 ``jti`` 是否已被吊销; 生产环境 Redis 故障时执行 fail-closed 拒绝放行。"""
    if not jti:
        return True

    now = time.monotonic()
    _prune_memory_blacklist(now)
    expires_at = _memory_blacklist.get(jti)
    if expires_at is not None and expires_at > now:
        return True

    redis_key = f"{_BLACKLIST_KEY_PREFIX}{jti}"
    try:
        client = get_redis_client()
        return bool(await client.exists(redis_key))
    except (RedisError, OSError, TimeoutError) as exc:
        if get_settings().APP_ENV == "production":
            logger.error("生产环境 Redis 令牌黑名单查询异常, 触发 fail-closed: err=%s", exc)
            raise ServiceUnavailableException("令牌吊销校验服务暂不可用") from exc
        logger.warning("非生产环境 Redis 令牌黑名单查询异常, 沿用内存表结果: err=%s", exc)
        return False


def _extract_bearer_token(auth: HTTPAuthorizationCredentials | None) -> str:
    """校验并提取 HTTP Bearer 凭证中的令牌正文。"""
    if auth is None or auth.scheme.lower() != "bearer" or not auth.credentials:
        raise UnauthorizedException("未提供有效的 Bearer 访问令牌")
    return auth.credentials


async def get_current_user(
    auth: Annotated[HTTPAuthorizationCredentials | None, Depends(http_bearer)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> User:
    """FastAPI 依赖: 验签 C 端令牌、检查黑名单并加载激活状态的用户实体。"""
    token = _extract_bearer_token(auth)
    payload = decode_client_access_token(token)
    if await is_jti_revoked(payload.jti):
        raise UnauthorizedException("访问令牌已吊销")

    stmt = (
        select(User)
        .options(selectinload(User.profile), selectinload(User.wallet))
        .where(User.id == payload.sub)
    )
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None:
        raise UnauthorizedException("用户不存在或登录态已失效")
    if user.status != "active":
        raise UnauthorizedException("账号已被禁用或注销")
    if user.token_version != payload.tv:
        raise UnauthorizedException("登录态已失效, 请重新登录")
    return user


async def get_optional_user(
    auth: Annotated[HTTPAuthorizationCredentials | None, Depends(http_bearer)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> User | None:
    """FastAPI 依赖: 未携带凭证时返回 ``None``, 携带凭证时执行完整 C 端鉴权。"""
    if auth is None:
        return None
    return await get_current_user(auth=auth, db=db)


async def get_current_admin(
    auth: Annotated[HTTPAuthorizationCredentials | None, Depends(http_bearer)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> AdminUser:
    """FastAPI 依赖: 验签后台令牌、检查黑名单并预加载部门与 RBAC 角色权限。"""
    token = _extract_bearer_token(auth)
    payload = decode_admin_access_token(token)
    if await is_jti_revoked(payload.jti):
        raise UnauthorizedException("后台访问令牌已吊销")

    stmt = (
        select(AdminUser)
        .options(
            selectinload(AdminUser.department),
            selectinload(AdminUser.roles).selectinload(AdminRole.permissions),
        )
        .where(AdminUser.id == payload.sub)
    )
    admin = (await db.execute(stmt)).scalar_one_or_none()
    if admin is None:
        raise UnauthorizedException("管理员账号不存在或登录态已失效")
    if admin.status != "active":
        raise UnauthorizedException("管理员账号已被禁用")
    if admin.token_version != payload.tv:
        raise UnauthorizedException("后台登录态已失效, 请重新登录")
    return admin


def collect_admin_permission_codes(admin: AdminUser) -> set[str]:
    """汇总管理员所有激活角色下处于激活状态的权限编码集合。"""
    codes: set[str] = set()
    for role in admin.roles:
        if role.status != "active":
            continue
        for perm in role.permissions:
            if perm.status == "active":
                codes.add(perm.code)
    return codes


class RequirePermission:
    """FastAPI 动态 RBAC 权限码声明式守卫 (超管默认放行, 否则 fail-closed)。"""

    def __init__(self, *permission_codes: str, require_all: bool = False) -> None:
        self.permission_codes: tuple[str, ...] = tuple(
            code.strip() for code in permission_codes if code.strip()
        )
        self.require_all = require_all

    async def __call__(
        self,
        current_admin: Annotated[AdminUser, Depends(get_current_admin)],
    ) -> AdminUser:
        if current_admin.is_super_admin or not self.permission_codes:
            return current_admin

        owned_codes = collect_admin_permission_codes(current_admin)
        permitted = (
            all(code in owned_codes for code in self.permission_codes)
            if self.require_all
            else any(code in owned_codes for code in self.permission_codes)
        )
        if not permitted:
            raise ForbiddenException(
                "缺少所需的后台操作权限",
                details={"required_permissions": list(self.permission_codes)},
            )
        return current_admin


async def require_super_admin(
    current_admin: Annotated[AdminUser, Depends(get_current_admin)],
) -> AdminUser:
    """FastAPI 依赖: 仅允许超级管理员访问受保护的高危后台接口。"""
    if not current_admin.is_super_admin:
        raise ForbiddenException("仅超级管理员可执行此操作")
    return current_admin


__all__ = [
    "ADMIN_AUDIENCE",
    "CLIENT_AUDIENCE",
    "RequirePermission",
    "TokenPayload",
    "clear_memory_blacklist",
    "collect_admin_permission_codes",
    "create_admin_access_token",
    "create_client_access_token",
    "decode_admin_access_token",
    "decode_client_access_token",
    "generate_refresh_token",
    "get_current_admin",
    "get_current_user",
    "get_optional_user",
    "hash_password",
    "hash_refresh_token",
    "http_bearer",
    "is_jti_revoked",
    "require_super_admin",
    "revoke_jti",
    "verify_password",
]
