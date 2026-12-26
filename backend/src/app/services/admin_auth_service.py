"""管理后台认证、Refresh Token 轮换防重放与动态嵌套菜单树构建服务。

所有后台会话严格限定于 ``ADMIN_AUDIENCE`` (``spikeai:admin``), 与 C 端物理隔离;
认证成功、失败、重放拦截与改密事件均写入不可篡改审计日志。

Usage:
    from app.services.admin_auth_service import login_admin, get_admin_me
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from fastapi import Request
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.core.audit import extract_client_ip, extract_user_agent, record_audit_log
from app.core.errors import BadRequestException, ForbiddenException, UnauthorizedException
from app.core.security import (
    ADMIN_AUDIENCE,
    collect_admin_permission_codes,
    create_admin_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    revoke_jti,
    verify_password,
)
from app.models.admin import AdminPermission, AdminRole, AdminUser
from app.models.user import RefreshToken
from app.schemas.admin_auth import (
    AdminChangePasswordRequest,
    AdminDepartmentBrief,
    AdminLoginRequest,
    AdminLoginResponse,
    AdminMenuNode,
    AdminMeResponse,
    AdminProfileOut,
    AdminRefreshRequest,
    AdminRoleBrief,
    AdminTokenPair,
    validate_admin_password_strength,
)


def build_admin_profile_out(admin: AdminUser) -> AdminProfileOut:
    """将已预加载关联关系的 ``AdminUser`` 实体转换为资料响应模型。"""
    department = (
        AdminDepartmentBrief.model_validate(admin.department)
        if admin.department is not None
        else None
    )
    roles = [AdminRoleBrief.model_validate(role) for role in admin.roles]
    return AdminProfileOut(
        id=admin.id,
        username=admin.username,
        email=admin.email,
        display_name=admin.display_name,
        avatar_url=admin.avatar_url,
        department_id=admin.department_id,
        department=department,
        is_super_admin=admin.is_super_admin,
        status=admin.status,  # type: ignore[arg-type]
        last_login_at=admin.last_login_at,
        created_at=admin.created_at,
        roles=roles,
    )


async def build_admin_permissions_and_menus(
    db: AsyncSession,
    admin: AdminUser,
) -> tuple[list[str], list[AdminMenuNode]]:
    """计算管理员激活权限码列表, 并动态构建排序后的嵌套菜单树。"""
    stmt = (
        select(AdminPermission)
        .where(AdminPermission.status == "active")
        .order_by(AdminPermission.sort_order.asc(), AdminPermission.code.asc())
    )
    all_perms = list((await db.execute(stmt)).scalars().all())
    by_id: dict[uuid.UUID, AdminPermission] = {perm.id: perm for perm in all_perms}

    owned_codes = collect_admin_permission_codes(admin)
    visible_menu_ids: set[uuid.UUID] = set()

    if admin.is_super_admin:
        effective_codes = sorted({perm.code for perm in all_perms} | owned_codes)
        visible_menu_ids = {perm.id for perm in all_perms if perm.resource_type == "menu"}
    else:
        effective_codes = sorted(owned_codes)
        for perm in all_perms:
            if perm.code not in owned_codes:
                continue
            cursor: AdminPermission | None = perm
            visited_chain: set[uuid.UUID] = set()
            while cursor is not None and cursor.id not in visited_chain:
                visited_chain.add(cursor.id)
                if cursor.resource_type == "menu":
                    visible_menu_ids.add(cursor.id)
                cursor = by_id.get(cursor.parent_id) if cursor.parent_id is not None else None

    children_map: dict[uuid.UUID | None, list[AdminPermission]] = defaultdict(list)
    for perm in all_perms:
        if perm.id not in visible_menu_ids:
            continue
        parent_key = perm.parent_id if perm.parent_id in visible_menu_ids else None
        children_map[parent_key].append(perm)

    def _build_branch(parent_id: uuid.UUID | None, visited: set[uuid.UUID]) -> list[AdminMenuNode]:
        nodes: list[AdminMenuNode] = []
        for perm in children_map.get(parent_id, []):
            if perm.id in visited:
                continue
            visited.add(perm.id)
            nodes.append(
                AdminMenuNode(
                    id=perm.id,
                    code=perm.code,
                    name=perm.name,
                    route_path=perm.route_path,
                    sort_order=perm.sort_order,
                    children=_build_branch(perm.id, visited),
                )
            )
        return nodes

    return effective_codes, _build_branch(None, set())


async def _load_admin_with_rbac(db: AsyncSession, admin_id: uuid.UUID) -> AdminUser | None:
    """按主键查询管理员并预加载部门与角色权限。"""
    stmt = (
        select(AdminUser)
        .options(
            selectinload(AdminUser.department),
            selectinload(AdminUser.roles).selectinload(AdminRole.permissions),
        )
        .where(AdminUser.id == admin_id)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def _issue_admin_token_pair(
    db: AsyncSession,
    *,
    admin: AdminUser,
    family_id: uuid.UUID,
    request: Request | None,
) -> tuple[AdminTokenPair, RefreshToken]:
    """签发后台 Access + Refresh Token 对并将 Refresh 摘要加入待提交会话。"""
    settings = get_settings()
    now = datetime.now(UTC)
    access_token, _jti, access_expires_at = create_admin_access_token(
        admin.id,
        admin.token_version,
    )
    raw_refresh, refresh_hash = generate_refresh_token()
    refresh_expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    refresh_record = RefreshToken(
        subject_id=admin.id,
        audience=ADMIN_AUDIENCE,
        family_id=family_id,
        token_hash=refresh_hash,
        expires_at=refresh_expires_at,
        ip_address=extract_client_ip(request),
        user_agent=extract_user_agent(request),
    )
    db.add(refresh_record)
    await db.flush()

    expires_in = max(1, int((access_expires_at - now).total_seconds()))
    pair = AdminTokenPair(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
        access_token_expires_at=access_expires_at,
        refresh_token_expires_at=refresh_expires_at,
    )
    return pair, refresh_record


async def login_admin(
    db: AsyncSession,
    payload: AdminLoginRequest,
    *,
    request: Request | None = None,
) -> AdminLoginResponse:
    """校验用户名或邮箱登录凭证, 签发后台隔离令牌并记录审计日志。"""
    account = payload.account.strip()
    stmt = (
        select(AdminUser)
        .options(
            selectinload(AdminUser.department),
            selectinload(AdminUser.roles).selectinload(AdminRole.permissions),
        )
        .where(
            or_(
                AdminUser.username == account,
                func.lower(AdminUser.email) == account.lower(),
            )
        )
    )
    admin = (await db.execute(stmt)).scalar_one_or_none()

    if admin is None or not await verify_password(payload.password, admin.hashed_password):
        await record_audit_log(
            db,
            actor_type="admin",
            actor_id=admin.id if admin is not None else None,
            actor_name=account,
            action="admin:auth:login",
            resource_type="admin_user",
            resource_id=str(admin.id) if admin is not None else "",
            status="failed",
            detail={"reason": "invalid_credentials"},
            request=request,
        )
        await db.commit()
        raise UnauthorizedException("管理员账号或密码错误")

    if admin.status != "active":
        await record_audit_log(
            db,
            actor_type="admin",
            actor_id=admin.id,
            actor_name=admin.username,
            action="admin:auth:login",
            resource_type="admin_user",
            resource_id=str(admin.id),
            status="denied",
            detail={"reason": "account_disabled"},
            request=request,
        )
        await db.commit()
        raise ForbiddenException("管理员账号已被禁用")

    token_pair, _refresh_record = await _issue_admin_token_pair(
        db,
        admin=admin,
        family_id=uuid.uuid4(),
        request=request,
    )
    admin.last_login_at = datetime.now(UTC)

    await record_audit_log(
        db,
        actor_type="admin",
        actor_id=admin.id,
        actor_name=admin.username,
        action="admin:auth:login",
        resource_type="admin_user",
        resource_id=str(admin.id),
        status="success",
        detail={"username": admin.username},
        request=request,
    )
    permissions, menus = await build_admin_permissions_and_menus(db, admin)
    profile = build_admin_profile_out(admin)
    await db.commit()

    return AdminLoginResponse(
        access_token=token_pair.access_token,
        refresh_token=token_pair.refresh_token,
        token_type=token_pair.token_type,
        expires_in=token_pair.expires_in,
        access_token_expires_at=token_pair.access_token_expires_at,
        refresh_token_expires_at=token_pair.refresh_token_expires_at,
        admin=profile,
        permissions=permissions,
        menus=menus,
    )


async def refresh_admin_tokens(
    db: AsyncSession,
    payload: AdminRefreshRequest,
    *,
    request: Request | None = None,
) -> AdminTokenPair:
    """执行后台 Refresh Token 轮换; 强校验 ``ADMIN_AUDIENCE`` 并对重放吊销全族。"""
    now = datetime.now(UTC)
    token_hash = hash_refresh_token(payload.refresh_token)
    stmt = (
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
    )
    current_rt = (await db.execute(stmt)).scalar_one_or_none()
    if current_rt is None or current_rt.audience != ADMIN_AUDIENCE:
        raise UnauthorizedException("后台刷新令牌无效")

    if current_rt.revoked_at is not None or current_rt.replaced_by_id is not None:
        await db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.family_id == current_rt.family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        await record_audit_log(
            db,
            actor_type="admin",
            actor_id=current_rt.subject_id,
            actor_name=str(current_rt.subject_id),
            action="admin:auth:refresh_replay",
            resource_type="refresh_token_family",
            resource_id=str(current_rt.family_id),
            status="denied",
            detail={"reason": "refresh_token_replay_detected"},
            request=request,
        )
        await db.commit()
        raise UnauthorizedException("检测到刷新令牌重放, 已吊销该会话家族")

    if current_rt.expires_at <= now:
        current_rt.revoked_at = now
        await db.commit()
        raise UnauthorizedException("后台刷新令牌已过期")

    admin = await _load_admin_with_rbac(db, current_rt.subject_id)
    if admin is None or admin.status != "active":
        current_rt.revoked_at = now
        await db.commit()
        raise UnauthorizedException("管理员账号不可用")

    new_pair, new_rt = await _issue_admin_token_pair(
        db,
        admin=admin,
        family_id=current_rt.family_id,
        request=request,
    )
    current_rt.revoked_at = now
    current_rt.replaced_by_id = new_rt.id

    await record_audit_log(
        db,
        actor_type="admin",
        actor_id=admin.id,
        actor_name=admin.username,
        action="admin:auth:refresh",
        resource_type="admin_user",
        resource_id=str(admin.id),
        status="success",
        detail={"family_id": str(current_rt.family_id)},
        request=request,
    )
    await db.commit()
    return new_pair


async def logout_admin(
    db: AsyncSession,
    *,
    admin: AdminUser,
    access_token_jti: str,
    access_token_exp: int,
    refresh_token: str | None = None,
    request: Request | None = None,
) -> None:
    """吊销当前后台 Access Token (``jti``) 及可选的 Refresh Token, 并写审计日志。"""
    now = datetime.now(UTC)
    ttl_seconds = max(1, access_token_exp - int(now.timestamp()))
    await revoke_jti(access_token_jti, ttl_seconds)

    if refresh_token:
        token_hash = hash_refresh_token(refresh_token)
        await db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.token_hash == token_hash,
                RefreshToken.subject_id == admin.id,
                RefreshToken.audience == ADMIN_AUDIENCE,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

    await record_audit_log(
        db,
        actor_type="admin",
        actor_id=admin.id,
        actor_name=admin.username,
        action="admin:auth:logout",
        resource_type="admin_user",
        resource_id=str(admin.id),
        status="success",
        detail={"revoked_jti": access_token_jti},
        request=request,
    )
    await db.commit()


async def get_admin_me(db: AsyncSession, admin: AdminUser) -> AdminMeResponse:
    """组装当前管理员资料、角色列表、激活权限码集合与动态嵌套菜单树。"""
    profile = build_admin_profile_out(admin)
    permissions, menus = await build_admin_permissions_and_menus(db, admin)
    return AdminMeResponse(
        profile=profile,
        roles=profile.roles,
        permissions=permissions,
        menus=menus,
    )


async def change_admin_password(
    db: AsyncSession,
    *,
    admin: AdminUser,
    payload: AdminChangePasswordRequest,
    access_token_jti: str,
    access_token_exp: int,
    request: Request | None = None,
) -> None:
    """自主改密: 校验旧密与强度 -> 递增 ``token_version`` -> 吊销全量 Admin Refresh 与当前 jti。"""
    if not await verify_password(payload.old_password, admin.hashed_password):
        await record_audit_log(
            db,
            actor_type="admin",
            actor_id=admin.id,
            actor_name=admin.username,
            action="admin:auth:change_password",
            resource_type="admin_user",
            resource_id=str(admin.id),
            status="failed",
            detail={"reason": "incorrect_old_password"},
            request=request,
        )
        await db.commit()
        raise BadRequestException("当前旧密码不正确")

    if payload.new_password == payload.old_password:
        raise BadRequestException("新密码不能与当前旧密码相同")

    try:
        validate_admin_password_strength(payload.new_password)
    except ValueError as exc:
        raise BadRequestException(str(exc)) from exc

    now = datetime.now(UTC)
    admin.hashed_password = await hash_password(payload.new_password)
    admin.token_version += 1

    await db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.subject_id == admin.id,
            RefreshToken.audience == ADMIN_AUDIENCE,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > now,
        )
        .values(revoked_at=now)
    )

    ttl_seconds = max(1, access_token_exp - int(now.timestamp()))
    await revoke_jti(access_token_jti, ttl_seconds)

    await record_audit_log(
        db,
        actor_type="admin",
        actor_id=admin.id,
        actor_name=admin.username,
        action="admin:auth:change_password",
        resource_type="admin_user",
        resource_id=str(admin.id),
        status="success",
        detail={"new_token_version": admin.token_version},
        request=request,
    )
    await db.commit()


__all__ = [
    "build_admin_permissions_and_menus",
    "build_admin_profile_out",
    "change_admin_password",
    "get_admin_me",
    "login_admin",
    "logout_admin",
    "refresh_admin_tokens",
]
