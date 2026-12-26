"""管理后台动态 RBAC 服务 (组织部门树、权限树、角色防膨胀与管理员防提权治理)。

强制执行绝对防提权与不可篡改审计红线:
- 非超管创建或修改角色时, 目标权限集必须为自身持有权限的子集且禁操作 ``super_admin``;
- 非超管严禁创建/编辑/重置任何 ``is_super_admin=True`` 账号, 严禁赋予越级角色;
- 禁止删除 ``is_system=True`` 系统内置角色, 禁止管理员禁用自己;
- 重置密码、禁用账号或缩减角色时, 递增 ``token_version`` 并吊销未过期后台 RefreshToken。

Usage:
    from app.services.admin_rbac_service import create_role, reset_admin_password
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal, NoReturn, Protocol, cast

from fastapi import Request
from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import record_audit_log
from app.core.errors import (
    BadRequestException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
)
from app.core.response import PaginatedData
from app.core.security import ADMIN_AUDIENCE, collect_admin_permission_codes, hash_password
from app.models.admin import AdminDepartment, AdminPermission, AdminRole, AdminUser
from app.models.user import RefreshToken
from app.schemas import admin_rbac as s
from app.schemas.admin_auth import AdminRoleBrief, validate_admin_password_strength


class _TreeRow(Protocol):
    id: uuid.UUID
    parent_id: uuid.UUID | None


def _status_lit(raw: str) -> Literal["active", "disabled"]:
    return cast(Literal["active", "disabled"], raw)


def _check_pwd(raw: str) -> None:
    try:
        validate_admin_password_strength(raw)
    except ValueError as exc:
        raise BadRequestException(str(exc)) from exc


def _copy_present(target: object, payload: object, fields: tuple[str, ...]) -> None:
    for f in fields:
        if (val := getattr(payload, f)) is not None:
            setattr(target, f, val)


def _build_tree[RowT: _TreeRow, NodeT](
    rows: Sequence[RowT], make_node: Callable[[RowT, list[NodeT]], NodeT]
) -> list[NodeT]:
    """将有序扁平记录按 ``parent_id`` 组装为防环嵌套树。"""
    valid_ids = {r.id for r in rows}
    by_parent: dict[uuid.UUID | None, list[RowT]] = defaultdict(list)
    for row in rows:
        by_parent[row.parent_id if row.parent_id in valid_ids else None].append(row)

    def _walk(pid: uuid.UUID | None, seen: set[uuid.UUID]) -> list[NodeT]:
        out: list[NodeT] = []
        for item in by_parent.get(pid, []):
            if item.id not in seen:
                seen.add(item.id)
                out.append(make_node(item, _walk(item.id, seen)))
        return out

    return _walk(None, set())


@dataclass(slots=True)
class _OpCtx:
    """单次 RBAC 写操作的审计落盘与防提权拦截上下文。"""

    db: AsyncSession
    op: AdminUser
    action: str
    rtype: str
    req: Request | None

    async def _log(
        self, rid: str, status: Literal["success", "denied", "failed"], detail: dict[str, Any]
    ) -> None:
        await record_audit_log(
            self.db, actor_type="admin", actor_id=self.op.id, actor_name=self.op.username,
            action=self.action, resource_type=self.rtype, resource_id=rid,
            status=status, detail=detail, request=self.req,
        )

    async def finish(self, rid: str, detail: dict[str, Any]) -> None:
        await self.db.flush()
        await self._log(rid, "success", detail)
        await self.db.commit()

    async def deny(self, rid: str, msg: str, reason: str, **extra: Any) -> NoReturn:
        detail: dict[str, Any] = {"reason": reason, **extra}
        await self._log(rid, "denied", detail)
        await self.db.commit()
        raise ForbiddenException(msg, details=detail)

    async def require_subset(self, rid: str, codes: set[str], msg: str, reason: str) -> None:
        if not self.op.is_super_admin:
            overflow = sorted(codes - collect_admin_permission_codes(self.op))
            if overflow:
                await self.deny(rid, msg, reason, overflow=overflow)

    async def require_roles_assignable(self, rid: str, roles: list[AdminRole]) -> None:
        if self.op.is_super_admin:
            return
        if any(r.code == "super_admin" for r in roles):
            await self.deny(
                rid, "非超级管理员禁止分配 super_admin 角色",
                "super_admin_role_assignment_forbidden",
            )
        await self.require_subset(
            rid, {p.code for r in roles for p in r.permissions},
            "禁止分配包含超出自身权限的角色", "role_permission_escalation_blocked",
        )


async def _revoke_admin_refresh_tokens(db: AsyncSession, admin_id: uuid.UUID) -> None:
    now = datetime.now(UTC)
    stmt = update(RefreshToken).where(
        RefreshToken.subject_id == admin_id, RefreshToken.audience == ADMIN_AUDIENCE,
        RefreshToken.revoked_at.is_(None), RefreshToken.expires_at > now,
    ).values(revoked_at=now)
    await db.execute(stmt)


async def _ensure_absent(
    db: AsyncSession, stmt: Select[Any], msg: str, details: dict[str, object] | None = None
) -> None:
    if (await db.execute(stmt)).scalar_one_or_none() is not None:
        raise ConflictException(msg, details=details)


async def _count_rows(db: AsyncSession, stmt: Select[Any]) -> int:
    return int((await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one())


def _to_dept_node(
    dept: AdminDepartment, children: list[s.DepartmentNode] | None = None
) -> s.DepartmentNode:
    return s.DepartmentNode.model_validate(dept).model_copy(update={"children": children or []})


def _to_role_out(role: AdminRole) -> s.RoleOut:
    perms = sorted(role.permissions, key=lambda p: (p.sort_order, p.code))
    return s.RoleOut(
        id=role.id, code=role.code, name=role.name, description=role.description,
        is_system=role.is_system, status=_status_lit(role.status),
        permission_ids=[p.id for p in perms], permission_codes=[p.code for p in perms],
        created_at=role.created_at, updated_at=role.updated_at,
    )


def _to_admin_user_out(admin: AdminUser) -> s.AdminUserOut:
    return s.AdminUserOut(
        id=admin.id, username=admin.username, email=admin.email, display_name=admin.display_name,
        avatar_url=admin.avatar_url, department_id=admin.department_id,
        department_name=admin.department.name if admin.department is not None else None,
        is_super_admin=admin.is_super_admin, status=_status_lit(admin.status),
        token_version=admin.token_version, last_login_at=admin.last_login_at,
        created_at=admin.created_at, updated_at=admin.updated_at,
        roles=[AdminRoleBrief.model_validate(r) for r in admin.roles],
    )


async def _ensure_dept(db: AsyncSession, did: uuid.UUID, label: str = "部门") -> AdminDepartment:
    q = select(AdminDepartment).where(AdminDepartment.id == did)
    dept = (await db.execute(q)).scalar_one_or_none()
    if dept is None:
        raise NotFoundException(f"{label}不存在", details={"department_id": str(did)})
    return dept


async def _opt_dept(
    db: AsyncSession, did: uuid.UUID | None, lbl: str = "所属部门"
) -> AdminDepartment | None:
    return await _ensure_dept(db, did, lbl) if did is not None else None


async def _require_role(db: AsyncSession, role_id: uuid.UUID) -> AdminRole:
    q = select(AdminRole).options(selectinload(AdminRole.permissions))
    role = (await db.execute(q.where(AdminRole.id == role_id))).scalar_one_or_none()
    if role is None:
        raise NotFoundException("角色不存在", details={"role_id": str(role_id)})
    return role


async def _load_by_ids[ModelT: (AdminPermission, AdminRole)](
    db: AsyncSession, model: type[ModelT], ids: list[uuid.UUID], label: str, key: str,
    *, with_perms: bool = False,
) -> list[ModelT]:
    unique_ids = list(dict.fromkeys(ids))
    if not unique_ids:
        return []
    stmt = select(model).where(model.id.in_(unique_ids))
    if with_perms and model is AdminRole:
        stmt = stmt.options(selectinload(AdminRole.permissions))
    rows = list((await db.execute(stmt)).scalars().all())
    if len(rows) != len(unique_ids):
        missing = [str(uid) for uid in unique_ids if uid not in {r.id for r in rows}]
        raise BadRequestException(f"存在无效的{label} ID", details={key: missing})
    return rows


async def _load_perms(db: AsyncSession, ids: list[uuid.UUID]) -> list[AdminPermission]:
    return await _load_by_ids(db, AdminPermission, ids, "权限", "missing_permission_ids")


async def _load_roles(db: AsyncSession, ids: list[uuid.UUID]) -> list[AdminRole]:
    return await _load_by_ids(db, AdminRole, ids, "角色", "missing_role_ids", with_perms=True)


async def list_department_tree(db: AsyncSession) -> list[s.DepartmentNode]:
    """查询全部组织部门并构建有序嵌套树结构。"""
    q = select(AdminDepartment).order_by(AdminDepartment.sort_order, AdminDepartment.code)
    return _build_tree(list((await db.execute(q)).scalars().all()), _to_dept_node)


async def create_department(
    db: AsyncSession, *, operator: AdminUser, payload: s.DepartmentCreateRequest,
    request: Request | None = None,
) -> s.DepartmentNode:
    """创建组织部门并写入同事务审计日志。"""
    ctx = _OpCtx(db, operator, "admin:rbac:department:create", "admin_department", request)
    await _ensure_absent(
        db, select(AdminDepartment).where(AdminDepartment.code == payload.code), "部门编码已存在"
    )
    await _opt_dept(db, payload.parent_id, "上级部门")
    dept = AdminDepartment(
        name=payload.name, code=payload.code, parent_id=payload.parent_id,
        sort_order=payload.sort_order, status=payload.status,
    )
    db.add(dept)
    await db.flush()
    await ctx.finish(str(dept.id), {"code": dept.code, "name": dept.name})
    await db.refresh(dept)
    return _to_dept_node(dept)


async def update_department(
    db: AsyncSession, *, operator: AdminUser, department_id: uuid.UUID,
    payload: s.DepartmentUpdateRequest, request: Request | None = None,
) -> s.DepartmentNode:
    """更新组织部门信息 (含防循环父级校验) 并记录审计日志。"""
    ctx = _OpCtx(db, operator, "admin:rbac:department:update", "admin_department", request)
    dept = await _ensure_dept(db, department_id)
    if "parent_id" in payload.model_fields_set:
        new_pid = payload.parent_id
        if new_pid == dept.id:
            raise BadRequestException("不能将部门自身设为上级部门")
        if new_pid is not None:
            rows = (await db.execute(select(AdminDepartment))).scalars().all()
            parent_map = {r.id: r.parent_id for r in rows}
            if new_pid not in parent_map:
                raise NotFoundException("上级部门不存在", details={"parent_id": str(new_pid)})
            cursor: uuid.UUID | None = new_pid
            seen: set[uuid.UUID] = set()
            while cursor is not None and cursor not in seen:
                if cursor == dept.id:
                    raise BadRequestException("部门上级变更将形成循环引用")
                seen.add(cursor)
                cursor = parent_map.get(cursor)
        dept.parent_id = new_pid
    _copy_present(dept, payload, ("name", "sort_order", "status"))
    await ctx.finish(str(dept.id), {"fields": sorted(payload.model_fields_set)})
    await db.refresh(dept)
    return _to_dept_node(dept)


async def delete_department(
    db: AsyncSession, *, operator: AdminUser, department_id: uuid.UUID,
    request: Request | None = None,
) -> None:
    """删除组织部门; 存在子部门或挂载管理员时一律拒绝。"""
    ctx = _OpCtx(db, operator, "admin:rbac:department:delete", "admin_department", request)
    dept = await _ensure_dept(db, department_id)
    sub_q = select(AdminDepartment.id).where(AdminDepartment.parent_id == department_id)
    if await _count_rows(db, sub_q) > 0:
        raise ConflictException("该部门下存在子部门, 请先迁移或删除子部门")
    mem_q = select(AdminUser.id).where(AdminUser.department_id == department_id)
    if await _count_rows(db, mem_q) > 0:
        raise ConflictException("该部门下仍有挂载管理员, 请先调整管理员所属部门")
    dept_code = dept.code
    await db.delete(dept)
    await ctx.finish(str(department_id), {"code": dept_code})


async def list_permission_tree(db: AsyncSession) -> list[s.PermissionNode]:
    """查询全量权限目录并构建有序嵌套权限树。"""
    q = select(AdminPermission).order_by(AdminPermission.sort_order, AdminPermission.code)
    rows = list((await db.execute(q)).scalars().all())
    return _build_tree(
        rows, lambda p, ch: s.PermissionNode.model_validate(p).model_copy(update={"children": ch})
    )


async def list_roles(db: AsyncSession) -> list[s.RoleOut]:
    """查询全部动态 RBAC 角色及其权限集合。"""
    q = select(AdminRole).options(selectinload(AdminRole.permissions)).order_by(
        AdminRole.is_system.desc(), AdminRole.created_at
    )
    return [_to_role_out(r) for r in (await db.execute(q)).scalars().all()]


async def create_role(
    db: AsyncSession, *, operator: AdminUser, payload: s.RoleCreateRequest,
    request: Request | None = None,
) -> s.RoleOut:
    """创建动态角色 (强制防权限膨胀并禁止非超管操作 ``super_admin``)。"""
    ctx = _OpCtx(db, operator, "admin:rbac:role:create", "admin_role", request)
    if not operator.is_super_admin and payload.code == "super_admin":
        await ctx.deny(
            payload.code, "非超管禁止操作 super_admin 角色", "super_admin_role_protected"
        )
    perms = await _load_perms(db, payload.permission_ids)
    await ctx.require_subset(
        payload.code, {p.code for p in perms},
        "禁止授予超出操作者自身范围的权限", "permission_escalation_blocked",
    )
    dup_q = select(AdminRole).where(AdminRole.code == payload.code)
    await _ensure_absent(db, dup_q, "角色编码已存在", {"code": payload.code})
    role = AdminRole(
        code=payload.code, name=payload.name, description=payload.description,
        is_system=False, status=payload.status, permissions=perms,
    )
    db.add(role)
    await db.flush()
    await ctx.finish(str(role.id), {"code": role.code, "permission_count": len(perms)})
    await db.refresh(role)
    return _to_role_out(role)


async def update_role(
    db: AsyncSession, *, operator: AdminUser, role_id: uuid.UUID,
    payload: s.RoleUpdateRequest, request: Request | None = None,
) -> s.RoleOut:
    """更新动态角色 (强制防权限膨胀与 ``super_admin`` 保护)。"""
    ctx = _OpCtx(db, operator, "admin:rbac:role:update", "admin_role", request)
    role = await _require_role(db, role_id)
    rid = str(role.id)
    if not operator.is_super_admin and role.code == "super_admin":
        await ctx.deny(rid, "非超级管理员禁止修改 super_admin 角色", "super_admin_role_protected")
    await ctx.require_subset(
        rid, {p.code for p in role.permissions}, "无权修改超范围角色", "role_exceeds_operator_scope"
    )
    new_perms: list[AdminPermission] | None = None
    if payload.permission_ids is not None:
        new_perms = await _load_perms(db, payload.permission_ids)
        await ctx.require_subset(
            rid, {p.code for p in new_perms},
            "禁止授予超出操作者自身范围的权限", "permission_escalation_blocked",
        )
    if payload.status is not None and role.code == "super_admin" and payload.status != "active":
        raise BadRequestException("禁止禁用系统内置 super_admin 角色")
    _copy_present(role, payload, ("name", "description", "status"))
    if new_perms is not None:
        role.permissions = new_perms
    await ctx.finish(rid, {"code": role.code, "fields": sorted(payload.model_fields_set)})
    await db.refresh(role)
    return _to_role_out(role)


async def delete_role(
    db: AsyncSession, *, operator: AdminUser, role_id: uuid.UUID, request: Request | None = None,
) -> None:
    """删除角色; 严格禁止删除 ``is_system=True`` 内置角色。"""
    ctx = _OpCtx(db, operator, "admin:rbac:role:delete", "admin_role", request)
    role = await _require_role(db, role_id)
    rid = str(role.id)
    if role.is_system or role.code == "super_admin":
        await ctx.deny(rid, "系统内置角色禁止删除", "system_role_protected", code=role.code)
    await ctx.require_subset(
        rid, {p.code for p in role.permissions}, "无权删除超范围角色", "role_exceeds_operator_scope"
    )
    role_code = role.code
    await db.delete(role)
    await ctx.finish(str(role_id), {"code": role_code})


async def list_admin_users(
    db: AsyncSession, *, keyword: str | None = None, status: str | None = None,
    department_id: uuid.UUID | None = None, page: int = 1, page_size: int = 20,
) -> PaginatedData[s.AdminUserOut]:
    """分页查询后台管理员列表 (预加载部门与角色, 零 N+1)。"""
    base_stmt = select(AdminUser)
    if keyword and keyword.strip():
        pat = f"%{keyword.strip()}%"
        base_stmt = base_stmt.where(
            or_(
                AdminUser.username.ilike(pat), AdminUser.email.ilike(pat),
                AdminUser.display_name.ilike(pat),
            )
        )
    if status:
        base_stmt = base_stmt.where(AdminUser.status == status.strip())
    if department_id is not None:
        base_stmt = base_stmt.where(AdminUser.department_id == department_id)

    total = await _count_rows(db, base_stmt)
    offset = (page - 1) * page_size
    rows_stmt = (
        base_stmt.options(selectinload(AdminUser.department), selectinload(AdminUser.roles))
        .order_by(AdminUser.created_at.desc(), AdminUser.id.desc())
        .offset(offset).limit(page_size)
    )
    items = [_to_admin_user_out(r) for r in (await db.execute(rows_stmt)).scalars().all()]
    return PaginatedData[s.AdminUserOut](
        items=items, total=total, page=page, page_size=page_size,
        has_more=(offset + len(items)) < total,
    )


async def create_admin_user(
    db: AsyncSession, *, operator: AdminUser, payload: s.AdminUserCreateRequest,
    request: Request | None = None,
) -> s.AdminUserOut:
    """创建后台管理员账号 (强制执行绝对防提权检查)。"""
    ctx = _OpCtx(db, operator, "admin:rbac:user:create", "admin_user", request)
    if payload.is_super_admin and not operator.is_super_admin:
        await ctx.deny(
            payload.username, "非超级管理员禁止创建超级管理员账号", "super_admin_creation_forbidden"
        )
    roles = await _load_roles(db, payload.role_ids)
    await ctx.require_roles_assignable(payload.username, roles)
    _check_pwd(payload.password)

    email = str(payload.email).strip().lower()
    dup_q = select(AdminUser).where(
        or_(AdminUser.username == payload.username, func.lower(AdminUser.email) == email)
    )
    await _ensure_absent(db, dup_q, "管理员用户名或邮箱已存在")
    dept = await _opt_dept(db, payload.department_id)
    hashed = await hash_password(payload.password)
    new_admin = AdminUser(
        username=payload.username, email=email, hashed_password=hashed,
        display_name=payload.display_name, avatar_url=payload.avatar_url,
        department_id=payload.department_id, is_super_admin=payload.is_super_admin,
        status=payload.status, roles=roles, department=dept,
    )
    db.add(new_admin)
    await db.flush()
    detail = {"username": new_admin.username, "is_super_admin": new_admin.is_super_admin}
    await ctx.finish(str(new_admin.id), detail)
    return _to_admin_user_out(new_admin)


async def update_admin_user(
    db: AsyncSession, *, operator: AdminUser, target_admin_id: uuid.UUID,
    payload: s.AdminUserUpdateRequest, request: Request | None = None,
) -> s.AdminUserOut:
    """更新后台管理员信息与角色; 禁用或缩权时递增 ``token_version`` 并吊销未过期会话。"""
    ctx = _OpCtx(db, operator, "admin:rbac:user:update", "admin_user", request)
    stmt = select(AdminUser).options(
        selectinload(AdminUser.department),
        selectinload(AdminUser.roles).selectinload(AdminRole.permissions),
    ).where(AdminUser.id == target_admin_id)
    target = (await db.execute(stmt)).scalar_one_or_none()
    if target is None:
        raise NotFoundException("目标管理员不存在", details={"admin_id": str(target_admin_id)})

    tid = str(target.id)
    if target.is_super_admin and not operator.is_super_admin:
        await ctx.deny(tid, "非超级管理员禁止编辑超级管理员账号", "super_admin_target_protected")
    flag_changed = (
        payload.is_super_admin is not None and payload.is_super_admin != target.is_super_admin
    )
    if flag_changed and not operator.is_super_admin:
        await ctx.deny(tid, "非超管禁止变更超管标识", "super_admin_flag_escalation_forbidden")
    if payload.status == "disabled" and target.id == operator.id:
        await ctx.deny(tid, "禁止管理员禁用自己的账号", "self_disable_forbidden")
    new_roles: list[AdminRole] | None = None
    if payload.role_ids is not None:
        new_roles = await _load_roles(db, payload.role_ids)
        await ctx.require_roles_assignable(tid, new_roles)
    if payload.email is not None:
        email = str(payload.email).strip().lower()
        dup_q = select(AdminUser).where(
            func.lower(AdminUser.email) == email, AdminUser.id != target.id
        )
        await _ensure_absent(db, dup_q, "邮箱已被其他管理员使用")
        target.email = email
    if "department_id" in payload.model_fields_set:
        target.department = await _opt_dept(db, payload.department_id)
        target.department_id = payload.department_id
    must_revoke = (
        (payload.is_super_admin is False and target.is_super_admin)
        or (payload.status == "disabled" and target.status != "disabled")
    )
    _copy_present(target, payload, ("display_name", "avatar_url", "is_super_admin", "status"))
    if new_roles is not None:
        old_perms = {p.code for r in target.roles for p in r.permissions}
        new_perms = {p.code for r in new_roles for p in r.permissions}
        shrunk = bool({r.id for r in target.roles} - {r.id for r in new_roles}) or bool(
            old_perms - new_perms
        )
        must_revoke = must_revoke or shrunk
        target.roles = new_roles
    if must_revoke:
        target.token_version += 1
        await _revoke_admin_refresh_tokens(db, target.id)
    detail = {"fields": sorted(payload.model_fields_set), "sessions_revoked": must_revoke}
    await ctx.finish(tid, detail)
    return _to_admin_user_out(target)


async def reset_admin_password(
    db: AsyncSession, *, operator: AdminUser, target_admin_id: uuid.UUID,
    payload: s.AdminResetPasswordRequest, request: Request | None = None,
) -> AdminUser:
    """重置指定管理员密码; 非超管严禁重置超管密码, 成功后递增 ``token_version`` 并吊销会话。"""
    ctx = _OpCtx(db, operator, "admin:rbac:user:reset_password", "admin_user", request)
    q = select(AdminUser).where(AdminUser.id == target_admin_id)
    target = (await db.execute(q)).scalar_one_or_none()
    if target is None:
        raise NotFoundException("目标管理员不存在", details={"admin_id": str(target_admin_id)})
    if target.is_super_admin and not operator.is_super_admin:
        await ctx.deny(
            str(target.id), "非超级管理员禁止重置超级管理员密码",
            "super_admin_password_reset_forbidden",
        )
    _check_pwd(payload.new_password)
    target.hashed_password = await hash_password(payload.new_password)
    target.token_version += 1
    await _revoke_admin_refresh_tokens(db, target.id)
    detail = {"target_username": target.username, "new_token_version": target.token_version}
    await ctx.finish(str(target.id), detail)
    return target


__all__ = [
    "create_admin_user", "create_department", "create_role", "delete_department", "delete_role",
    "list_admin_users", "list_department_tree", "list_permission_tree", "list_roles",
    "reset_admin_password", "update_admin_user", "update_department", "update_role",
]
