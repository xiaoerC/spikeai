"""管理后台动态 RBAC 路由 (`/api/v1/admin/rbac/*`)。

全量接口均受细粒度 ``RequirePermission(...)`` 守卫保护, 并由服务层落实绝对防提权与审计闭环。

Usage:
    from app.api.v1.admin.rbac import router
"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_db
from app.core.response import ApiResponse, PaginatedData, ok
from app.core.security import RequirePermission
from app.models.admin import AdminUser
from app.schemas.admin_rbac import (
    AdminActionAck,
    AdminResetPasswordRequest,
    AdminUserCreateRequest,
    AdminUserOut,
    AdminUserUpdateRequest,
    DepartmentCreateRequest,
    DepartmentNode,
    DepartmentUpdateRequest,
    PermissionNode,
    RoleCreateRequest,
    RoleOut,
    RoleUpdateRequest,
)
from app.services import admin_rbac_service

router = APIRouter(prefix="/rbac", tags=["admin-rbac"])


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


@router.get(
    "/departments",
    response_model=ApiResponse[list[DepartmentNode]],
    summary="查询组织部门嵌套树",
)
async def list_departments(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:rbac:department:read"))],
) -> ApiResponse[list[DepartmentNode]]:
    """返回完整排序后的组织部门嵌套树结构。"""
    data = await admin_rbac_service.list_department_tree(db)
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "/departments",
    response_model=ApiResponse[DepartmentNode],
    status_code=status.HTTP_201_CREATED,
    summary="创建组织部门",
)
async def create_department(
    payload: DepartmentCreateRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:rbac:department:write"))],
) -> ApiResponse[DepartmentNode]:
    """创建新部门并写入同事务审计日志。"""
    data = await admin_rbac_service.create_department(
        db, operator=operator, payload=payload, request=request
    )
    return ok(data=data, message="部门创建成功", request_id=_request_id(request))


@router.patch(
    "/departments/{department_id}",
    response_model=ApiResponse[DepartmentNode],
    summary="更新组织部门",
)
async def update_department(
    department_id: uuid.UUID,
    payload: DepartmentUpdateRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:rbac:department:write"))],
) -> ApiResponse[DepartmentNode]:
    """更新部门名称、上级或排序状态。"""
    data = await admin_rbac_service.update_department(
        db,
        operator=operator,
        department_id=department_id,
        payload=payload,
        request=request,
    )
    return ok(data=data, message="部门更新成功", request_id=_request_id(request))


@router.delete(
    "/departments/{department_id}",
    response_model=ApiResponse[AdminActionAck],
    summary="删除组织部门",
)
async def delete_department(
    department_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:rbac:department:write"))],
) -> ApiResponse[AdminActionAck]:
    """删除无子部门且无挂载管理员的部门。"""
    await admin_rbac_service.delete_department(
        db, operator=operator, department_id=department_id, request=request
    )
    return ok(
        data=AdminActionAck(affected_id=department_id, detail="部门已删除"),
        message="部门删除成功",
        request_id=_request_id(request),
    )


@router.get(
    "/permissions",
    response_model=ApiResponse[list[PermissionNode]],
    summary="查询后台权限目录树",
)
async def list_permissions(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:rbac:permission:read"))],
) -> ApiResponse[list[PermissionNode]]:
    """返回完整嵌套的菜单/按钮/API 权限目录树。"""
    data = await admin_rbac_service.list_permission_tree(db)
    return ok(data=data, request_id=_request_id(request))


@router.get(
    "/roles",
    response_model=ApiResponse[list[RoleOut]],
    summary="查询动态 RBAC 角色列表",
)
async def list_roles(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:rbac:role:read"))],
) -> ApiResponse[list[RoleOut]]:
    """返回全部角色及其绑定的权限列表。"""
    data = await admin_rbac_service.list_roles(db)
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "/roles",
    response_model=ApiResponse[RoleOut],
    status_code=status.HTTP_201_CREATED,
    summary="创建动态 RBAC 角色",
)
async def create_role(
    payload: RoleCreateRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:rbac:role:write"))],
) -> ApiResponse[RoleOut]:
    """创建角色 (强制防权限膨胀校验)。"""
    data = await admin_rbac_service.create_role(
        db, operator=operator, payload=payload, request=request
    )
    return ok(data=data, message="角色创建成功", request_id=_request_id(request))


@router.patch(
    "/roles/{role_id}",
    response_model=ApiResponse[RoleOut],
    summary="更新动态 RBAC 角色",
)
async def update_role(
    role_id: uuid.UUID,
    payload: RoleUpdateRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:rbac:role:write"))],
) -> ApiResponse[RoleOut]:
    """更新角色元信息或权限集合 (强制防权限膨胀校验)。"""
    data = await admin_rbac_service.update_role(
        db, operator=operator, role_id=role_id, payload=payload, request=request
    )
    return ok(data=data, message="角色更新成功", request_id=_request_id(request))


@router.delete(
    "/roles/{role_id}",
    response_model=ApiResponse[AdminActionAck],
    summary="删除非内置 RBAC 角色",
)
async def delete_role(
    role_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:rbac:role:write"))],
) -> ApiResponse[AdminActionAck]:
    """删除自定义角色 (禁止删除系统内置角色)。"""
    await admin_rbac_service.delete_role(db, operator=operator, role_id=role_id, request=request)
    return ok(
        data=AdminActionAck(affected_id=role_id, detail="角色已删除"),
        message="角色删除成功",
        request_id=_request_id(request),
    )


@router.get(
    "/users",
    response_model=ApiResponse[PaginatedData[AdminUserOut]],
    summary="分页查询后台管理员列表",
)
async def list_admin_users(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:rbac:user:read"))],
    keyword: Annotated[str | None, Query(max_length=128)] = None,
    status_filter: Annotated[
        Literal["active", "disabled"] | None,
        Query(alias="status"),
    ] = None,
    department_id: Annotated[uuid.UUID | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ApiResponse[PaginatedData[AdminUserOut]]:
    """按关键字、状态与部门分页检索管理员列表。"""
    data = await admin_rbac_service.list_admin_users(
        db,
        keyword=keyword,
        status=status_filter,
        department_id=department_id,
        page=page,
        page_size=page_size,
    )
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "/users",
    response_model=ApiResponse[AdminUserOut],
    status_code=status.HTTP_201_CREATED,
    summary="创建后台管理员账号",
)
async def create_admin_user(
    payload: AdminUserCreateRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:rbac:user:write"))],
) -> ApiResponse[AdminUserOut]:
    """创建管理员账号 (严格禁止非超管创建超管或分配越级角色)。"""
    data = await admin_rbac_service.create_admin_user(
        db, operator=operator, payload=payload, request=request
    )
    return ok(data=data, message="管理员创建成功", request_id=_request_id(request))


@router.patch(
    "/users/{admin_id}",
    response_model=ApiResponse[AdminUserOut],
    summary="更新后台管理员信息与角色",
)
async def update_admin_user(
    admin_id: uuid.UUID,
    payload: AdminUserUpdateRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:rbac:user:write"))],
) -> ApiResponse[AdminUserOut]:
    """更新管理员资料、状态或角色 (禁用或缩权时立即吊销旧会话)。"""
    data = await admin_rbac_service.update_admin_user(
        db,
        operator=operator,
        target_admin_id=admin_id,
        payload=payload,
        request=request,
    )
    return ok(data=data, message="管理员更新成功", request_id=_request_id(request))


@router.post(
    "/users/{admin_id}/reset-password",
    response_model=ApiResponse[AdminActionAck],
    summary="重置指定管理员密码",
)
async def reset_admin_password(
    admin_id: uuid.UUID,
    payload: AdminResetPasswordRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:rbac:user:write"))],
) -> ApiResponse[AdminActionAck]:
    """重置管理员密码并强制递增 token_version 与吊销全部未过期会话。"""
    target = await admin_rbac_service.reset_admin_password(
        db,
        operator=operator,
        target_admin_id=admin_id,
        payload=payload,
        request=request,
    )
    return ok(
        data=AdminActionAck(affected_id=target.id, detail="密码已重置并吊销全部旧会话"),
        message="密码重置成功",
        request_id=_request_id(request),
    )


__all__ = ["router"]
