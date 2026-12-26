"""管理后台认证与动态菜单树接口 (`/api/v1/admin/auth/*`)。

所有端点均基于 ``JWT_ADMIN_SECRET`` + ``aud="spikeai:admin"`` 与 C 端物理隔离。

Usage:
    from app.api.v1.admin.auth import router
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_db
from app.core.rate_limit import RateLimitDependency
from app.core.response import ApiResponse, ok
from app.core.security import (
    decode_admin_access_token,
    get_current_admin,
    http_bearer,
)
from app.models.admin import AdminUser
from app.schemas.admin_auth import (
    AdminChangePasswordRequest,
    AdminLoginRequest,
    AdminLoginResponse,
    AdminLogoutRequest,
    AdminMeResponse,
    AdminRefreshRequest,
    AdminTokenPair,
)
from app.services import admin_auth_service

router = APIRouter(prefix="/auth", tags=["admin-auth"])

_LOGIN_RATE_LIMIT = Depends(
    RateLimitDependency("admin_auth_login", max_requests=10, window_seconds=60)
)
_REFRESH_RATE_LIMIT = Depends(
    RateLimitDependency("admin_auth_refresh", max_requests=30, window_seconds=60)
)


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


def _extract_jti_exp(auth: HTTPAuthorizationCredentials | None) -> tuple[str, int]:
    """从当前后台 Bearer 凭证解析 ``(jti, exp)`` 用于登出或改密黑名单吊销。"""
    if auth is None or not auth.credentials:
        return "", 0
    payload = decode_admin_access_token(auth.credentials)
    return payload.jti, payload.exp


@router.post(
    "/login",
    response_model=ApiResponse[AdminLoginResponse],
    dependencies=[_LOGIN_RATE_LIMIT],
    summary="管理员登录 (支持用户名或邮箱)",
)
async def admin_login(
    payload: AdminLoginRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[AdminLoginResponse]:
    """校验后台管理员凭证并签发隔离双令牌、权限集合与动态菜单树。"""
    data = await admin_auth_service.login_admin(db, payload, request=request)
    return ok(data=data, message="登录成功", request_id=_request_id(request))


@router.post(
    "/refresh",
    response_model=ApiResponse[AdminTokenPair],
    dependencies=[_REFRESH_RATE_LIMIT],
    summary="后台 Refresh Token 安全轮换",
)
async def admin_refresh(
    payload: AdminRefreshRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[AdminTokenPair]:
    """执行后台刷新令牌轮换, 命中重放时自动吊销整条令牌家族。"""
    data = await admin_auth_service.refresh_admin_tokens(db, payload, request=request)
    return ok(data=data, message="刷新成功", request_id=_request_id(request))


@router.post(
    "/logout",
    response_model=ApiResponse[None],
    summary="管理员退出登录",
)
async def admin_logout(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    current_admin: Annotated[AdminUser, Depends(get_current_admin)],
    auth: Annotated[HTTPAuthorizationCredentials | None, Depends(http_bearer)],
    payload: AdminLogoutRequest | None = None,
) -> ApiResponse[None]:
    """吊销当前后台 Access Token 与可选 Refresh Token 并写入审计日志。"""
    jti, exp = _extract_jti_exp(auth)
    await admin_auth_service.logout_admin(
        db,
        admin=current_admin,
        access_token_jti=jti,
        access_token_exp=exp,
        refresh_token=payload.refresh_token if payload is not None else None,
        request=request,
    )
    return ok(data=None, message="已退出登录", request_id=_request_id(request))


@router.get(
    "/me",
    response_model=ApiResponse[AdminMeResponse],
    summary="获取当前管理员资料、权限码与动态菜单树",
)
async def admin_me(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    current_admin: Annotated[AdminUser, Depends(get_current_admin)],
) -> ApiResponse[AdminMeResponse]:
    """返回当前管理员资料、角色列表、激活权限码及动态嵌套菜单树。"""
    data = await admin_auth_service.get_admin_me(db, current_admin)
    return ok(data=data, message="ok", request_id=_request_id(request))


@router.post(
    "/change-password",
    response_model=ApiResponse[None],
    summary="管理员自主修改密码",
)
async def admin_change_password(
    payload: AdminChangePasswordRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    current_admin: Annotated[AdminUser, Depends(get_current_admin)],
    auth: Annotated[HTTPAuthorizationCredentials | None, Depends(http_bearer)],
) -> ApiResponse[None]:
    """校验旧密并更新强密码, 同步递增 token_version、吊销全量会话并记录审计。"""
    jti, exp = _extract_jti_exp(auth)
    await admin_auth_service.change_admin_password(
        db,
        admin=current_admin,
        payload=payload,
        access_token_jti=jti,
        access_token_exp=exp,
        request=request,
    )
    return ok(data=None, message="密码修改成功, 请重新登录", request_id=_request_id(request))


__all__ = ["router"]
