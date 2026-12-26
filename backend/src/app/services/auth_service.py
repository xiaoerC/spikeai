"""C 端注册、登录、Refresh Token 轮换与重放全族吊销、登出及改密领域服务。

严格遵循双端隔离安全契约:
- C 端令牌固定绑定 ``CLIENT_AUDIENCE = "spikeai:client"`` 与 ``JWT_CLIENT_SECRET``;
- Refresh Token 仅持久化 SHA-256 摘要, 轮换时采用 ``FOR UPDATE`` 行锁并检测重放攻击,
  命中已撤销或已替换令牌即刻吊销同 ``family_id`` 全族会话;
- 修改密码原子递增 ``user.token_version`` 并批量吊销全部有效 Refresh Token 与当前 ``jti``。

Usage:
    from app.services.auth_service import AuthService

    token_data = await AuthService.login_user(db, payload, request_ctx=request)
"""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Final, Literal

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.core.audit import extract_client_ip, extract_user_agent, record_audit_log
from app.core.errors import (
    BadRequestException,
    ConflictException,
    ForbiddenException,
    UnauthorizedException,
)
from app.core.security import (
    CLIENT_AUDIENCE,
    create_client_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    revoke_jti,
    verify_password,
)
from app.models.user import RefreshToken, User, UserProfile, UserWallet
from app.schemas.auth import (
    AuthTokenData,
    ChangePasswordRequest,
    LoginRequest,
    LogoutData,
    RefreshTokenRequest,
    RegisterRequest,
)
from app.services.user_service import build_user_profile_data
from app.services.wallet_service import (
    INVITE_REWARD_STAR_COINS,
    REGISTER_BONUS_STAR_COINS,
    WalletService,
)

_INVITE_ALPHABET: Final[str] = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_INVITE_PREFIX: Final[str] = "NAR-"
_INVITE_RANDOM_LEN: Final[int] = 4
_MAX_INVITE_RETRIES: Final[int] = 10


def _ensure_utc(dt: datetime) -> datetime:
    """保证时间戳具备 UTC 时区信息。"""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _default_username(email: str, invite_code: str) -> str:
    """根据邮箱前缀与邀请码尾段生成非空默认展示昵称。"""
    local_part = email.split("@", 1)[0].strip()
    cleaned = "".join(ch for ch in local_part if ch.isalnum() or ch in ("_", "-", "."))[:24]
    return cleaned if len(cleaned) >= 2 else f"叙梦旅人{invite_code[-4:]}"


async def _generate_unique_invite_code(db: AsyncSession) -> str:
    """生成碰撞安全的唯一 8 位邀请码 (NAR-XXXX)。"""
    for _ in range(_MAX_INVITE_RETRIES):
        suffix = "".join(secrets.choice(_INVITE_ALPHABET) for _ in range(_INVITE_RANDOM_LEN))
        candidate = f"{_INVITE_PREFIX}{suffix}"
        exists = (
            await db.execute(select(User.id).where(User.invite_code == candidate))
        ).scalar_one_or_none()
        if exists is None:
            return candidate
    raise ConflictException("邀请码生成重试耗尽, 请稍后重试")


def _issue_session_tokens(
    db: AsyncSession,
    *,
    user: User,
    family_id: uuid.UUID,
    request_ctx: Request | None,
) -> tuple[str, str, int, RefreshToken]:
    """签发 C 端 Access Token 与新的 Refresh Token 持久化对象 (待 flush)。"""
    settings = get_settings()
    now = datetime.now(UTC)
    access_token, _jti, expires_at = create_client_access_token(user.id, user.token_version)
    raw_refresh, token_hash = generate_refresh_token()
    refresh_row = RefreshToken(
        id=uuid.uuid4(),
        subject_id=user.id,
        audience=CLIENT_AUDIENCE,
        family_id=family_id,
        token_hash=token_hash,
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        ip_address=extract_client_ip(request_ctx),
        user_agent=extract_user_agent(request_ctx),
        created_at=now,
    )
    db.add(refresh_row)
    return access_token, raw_refresh, max(1, int((expires_at - now).total_seconds())), refresh_row


def _build_token_response(
    access_token: str,
    raw_refresh: str,
    expires_in: int,
    user: User,
) -> AuthTokenData:
    """装配标准认证双令牌响应载荷。"""
    return AuthTokenData(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
        user=build_user_profile_data(user),
    )


async def _audit_auth(
    db: AsyncSession,
    *,
    actor_id: uuid.UUID | None,
    actor_name: str,
    action: str,
    resource_type: str = "user",
    resource_id: str = "",
    status: Literal["success", "denied", "failed"] = "success",
    detail: dict[str, Any] | None = None,
    request_ctx: Request | None = None,
) -> None:
    """统一写入 C 端认证审计日志 (与当前事务原子 flush)。"""
    await record_audit_log(
        db,
        actor_type="client",
        actor_id=actor_id,
        actor_name=actor_name,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        status=status,
        detail=detail,
        request=request_ctx,
    )


class AuthService:
    """C 端认证、令牌轮换与安全审计领域服务。"""

    @staticmethod
    async def register_user(
        db: AsyncSession,
        request: RegisterRequest,
        *,
        request_ctx: Request | None = None,
    ) -> AuthTokenData:
        """邮箱注册: 判重 -> Bcrypt 哈希 -> 邀请奖励与注册礼遇原子入账 -> 签发双令牌。"""
        email = str(request.email).strip().lower()
        if (await db.execute(select(User.id).where(User.email == email))).scalar_one_or_none():
            raise ConflictException("该邮箱已被注册", details={"email": email})

        inviter: User | None = None
        if request.invite_code:
            inviter_stmt = select(User).where(
                User.invite_code == request.invite_code,
                User.status == "active",
            )
            inviter = (await db.execute(inviter_stmt)).scalar_one_or_none()
            if inviter is None:
                raise BadRequestException(
                    "邀请码无效或已失效",
                    details={"invite_code": request.invite_code},
                )

        hashed_pw = await hash_password(request.password)
        invite_code = await _generate_unique_invite_code(db)
        username = request.username or _default_username(email, invite_code)
        now, user_id = datetime.now(UTC), uuid.uuid4()

        user = User(
            id=user_id,
            email=email,
            hashed_password=hashed_pw,
            status="active",
            token_version=1,
            invite_code=invite_code,
            invited_by_id=inviter.id if inviter is not None else None,
            created_at=now,
            updated_at=now,
        )
        profile = UserProfile(
            user_id=user_id,
            username=username,
            is_custom_username=request.username is not None,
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
            user_id=user_id,
            star_coins=0,
            moon_gems=0,
            version=0,
            created_at=now,
            updated_at=now,
        )
        user.profile, user.wallet = profile, wallet
        db.add_all([user, profile, wallet])
        try:
            await db.flush()
        except IntegrityError as exc:
            raise ConflictException("邮箱或邀请码已被占用") from exc

        await WalletService.credit_wallet(
            db,
            user_id=user_id,
            currency="star",
            amount=REGISTER_BONUS_STAR_COINS,
            tx_type="register_bonus",
            idempotency_key=f"register_bonus:{user_id}",
            reference_type="user",
            reference_id=str(user_id),
            description="新用户注册赠送星元",
        )
        if inviter is not None:
            await WalletService.credit_wallet(
                db,
                user_id=inviter.id,
                currency="star",
                amount=INVITE_REWARD_STAR_COINS,
                tx_type="invite_reward",
                idempotency_key=f"invite_reward:{inviter.id}:{user_id}",
                counterparty_user_id=user_id,
                reference_type="invite",
                reference_id=str(user_id),
                description=f"邀请好友注册奖励 ({username})",
            )

        access_token, raw_refresh, expires_in, _ = _issue_session_tokens(
            db, user=user, family_id=uuid.uuid4(), request_ctx=request_ctx
        )
        await db.flush()
        await _audit_auth(
            db,
            actor_id=user.id,
            actor_name=username,
            action="auth:register",
            resource_id=str(user.id),
            detail={
                "email": email,
                "invite_code": invite_code,
                "invited_by_id": str(inviter.id) if inviter is not None else None,
            },
            request_ctx=request_ctx,
        )
        await db.commit()
        return _build_token_response(access_token, raw_refresh, expires_in, user)

    @staticmethod
    async def login_user(
        db: AsyncSession,
        request: LoginRequest,
        *,
        request_ctx: Request | None = None,
    ) -> AuthTokenData:
        """校验邮箱密码与账号状态并签发双令牌; 成功与失败均记录审计日志。"""
        email = str(request.email).strip().lower()
        stmt = (
            select(User)
            .options(selectinload(User.profile), selectinload(User.wallet))
            .where(User.email == email)
        )
        user = (await db.execute(stmt)).scalar_one_or_none()
        if user is None or not await verify_password(request.password, user.hashed_password):
            await _audit_auth(
                db,
                actor_id=user.id if user is not None else None,
                actor_name=email,
                action="auth:login",
                resource_id=str(user.id) if user is not None else "",
                status="failed",
                detail={"email": email, "reason": "invalid_credentials"},
                request_ctx=request_ctx,
            )
            await db.commit()
            raise UnauthorizedException("邮箱或密码错误")

        actor_name = user.profile.username if user.profile is not None else email
        if user.status != "active":
            await _audit_auth(
                db,
                actor_id=user.id,
                actor_name=actor_name,
                action="auth:login",
                resource_id=str(user.id),
                status="failed",
                detail={"email": email, "reason": f"status_{user.status}"},
                request_ctx=request_ctx,
            )
            await db.commit()
            raise ForbiddenException("账号已被禁用或注销")

        access_token, raw_refresh, expires_in, _ = _issue_session_tokens(
            db, user=user, family_id=uuid.uuid4(), request_ctx=request_ctx
        )
        await db.flush()
        await _audit_auth(
            db,
            actor_id=user.id,
            actor_name=actor_name,
            action="auth:login",
            resource_id=str(user.id),
            detail={"email": email},
            request_ctx=request_ctx,
        )
        await db.commit()
        return _build_token_response(access_token, raw_refresh, expires_in, user)

    @staticmethod
    async def refresh_access_token(
        db: AsyncSession,
        request: RefreshTokenRequest,
        *,
        request_ctx: Request | None = None,
    ) -> AuthTokenData:
        """按 token_hash 加 FOR UPDATE 锁轮换 Refresh Token; 命中重放立即吊销整族。"""
        token_hash = hash_refresh_token(request.refresh_token)
        stmt = (
            select(RefreshToken)
            .where(
                RefreshToken.token_hash == token_hash,
                RefreshToken.audience == CLIENT_AUDIENCE,
            )
            .with_for_update()
        )
        record = (await db.execute(stmt)).scalar_one_or_none()
        if record is None:
            raise UnauthorizedException("刷新令牌无效或已失效")

        now = datetime.now(UTC)
        if record.revoked_at is not None or record.replaced_by_id is not None:
            family_stmt = (
                select(RefreshToken)
                .where(
                    RefreshToken.family_id == record.family_id,
                    RefreshToken.audience == CLIENT_AUDIENCE,
                    RefreshToken.revoked_at.is_(None),
                )
                .with_for_update()
            )
            family_rows = (await db.execute(family_stmt)).scalars().all()
            for item in family_rows:
                item.revoked_at = now
            await db.flush()
            await _audit_auth(
                db,
                actor_id=record.subject_id,
                actor_name=str(record.subject_id),
                action="auth:refresh_replay",
                resource_type="refresh_token_family",
                resource_id=str(record.family_id),
                status="denied",
                detail={"family_id": str(record.family_id), "revoked_count": len(family_rows)},
                request_ctx=request_ctx,
            )
            await db.commit()
            raise UnauthorizedException("检测到刷新令牌重放, 已吊销同族全部会话, 请重新登录")

        if _ensure_utc(record.expires_at) <= now:
            record.revoked_at = now
            await db.commit()
            raise UnauthorizedException("刷新令牌已过期, 请重新登录")

        user_stmt = (
            select(User)
            .options(selectinload(User.profile), selectinload(User.wallet))
            .where(User.id == record.subject_id)
        )
        user = (await db.execute(user_stmt)).scalar_one_or_none()
        if user is None or user.status != "active":
            record.revoked_at = now
            await db.commit()
            raise UnauthorizedException("账号不存在或已被禁用")

        access_token, raw_refresh, expires_in, new_record = _issue_session_tokens(
            db, user=user, family_id=record.family_id, request_ctx=request_ctx
        )
        await db.flush()
        record.revoked_at = now
        record.replaced_by_id = new_record.id
        await _audit_auth(
            db,
            actor_id=user.id,
            actor_name=user.profile.username if user.profile is not None else user.email,
            action="auth:refresh",
            resource_type="refresh_token",
            resource_id=str(new_record.id),
            detail={"family_id": str(record.family_id)},
            request_ctx=request_ctx,
        )
        await db.commit()
        return _build_token_response(access_token, raw_refresh, expires_in, user)

    @staticmethod
    async def logout_user(
        db: AsyncSession,
        *,
        user: User,
        access_jti: str,
        access_exp: int,
        refresh_token: str | None = None,
        request_ctx: Request | None = None,
    ) -> LogoutData:
        """吊销当前 Access Token jti 并撤销关联 Refresh Token。"""
        now = datetime.now(UTC)
        await revoke_jti(access_jti, max(1, access_exp - int(now.timestamp())))

        revoked_refresh = False
        if refresh_token:
            token_hash = hash_refresh_token(refresh_token)
            stmt = (
                select(RefreshToken)
                .where(
                    RefreshToken.token_hash == token_hash,
                    RefreshToken.subject_id == user.id,
                    RefreshToken.audience == CLIENT_AUDIENCE,
                    RefreshToken.revoked_at.is_(None),
                )
                .with_for_update()
            )
            if (record := (await db.execute(stmt)).scalar_one_or_none()) is not None:
                record.revoked_at = now
                revoked_refresh = True

        await _audit_auth(
            db,
            actor_id=user.id,
            actor_name=user.profile.username if user.profile is not None else user.email,
            action="auth:logout",
            resource_id=str(user.id),
            detail={"revoked_refresh_token": revoked_refresh},
            request_ctx=request_ctx,
        )
        await db.commit()
        return LogoutData(revoked=True)

    @staticmethod
    async def change_password(
        db: AsyncSession,
        *,
        user: User,
        request: ChangePasswordRequest,
        access_jti: str | None = None,
        access_exp: int | None = None,
        request_ctx: Request | None = None,
    ) -> LogoutData:
        """校验旧密码 -> 更新哈希 -> 递增 token_version -> 全端撤销有效 Refresh Token。"""
        actor_name = user.profile.username if user.profile is not None else user.email
        if not await verify_password(request.current_password, user.hashed_password):
            await _audit_auth(
                db,
                actor_id=user.id,
                actor_name=actor_name,
                action="auth:change_password",
                resource_id=str(user.id),
                status="failed",
                detail={"reason": "invalid_current_password"},
                request_ctx=request_ctx,
            )
            await db.commit()
            raise BadRequestException("当前密码不正确")

        new_hash = await hash_password(request.new_password)
        locked = (
            await db.execute(select(User).where(User.id == user.id).with_for_update())
        ).scalar_one_or_none()
        target = locked if locked is not None else user
        target.hashed_password = new_hash
        target.token_version += 1
        if target is not user:
            user.hashed_password = new_hash
            user.token_version = target.token_version

        now = datetime.now(UTC)
        active_stmt = (
            select(RefreshToken)
            .where(
                RefreshToken.subject_id == user.id,
                RefreshToken.audience == CLIENT_AUDIENCE,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > now,
            )
            .with_for_update()
        )
        active_tokens = (await db.execute(active_stmt)).scalars().all()
        for item in active_tokens:
            item.revoked_at = now

        if access_jti and access_exp is not None:
            await revoke_jti(access_jti, max(1, access_exp - int(now.timestamp())))

        await _audit_auth(
            db,
            actor_id=user.id,
            actor_name=actor_name,
            action="auth:change_password",
            resource_id=str(user.id),
            detail={
                "token_version": target.token_version,
                "revoked_refresh_tokens": len(active_tokens),
            },
            request_ctx=request_ctx,
        )
        await db.commit()
        return LogoutData(revoked=True)


__all__ = ["AuthService"]
