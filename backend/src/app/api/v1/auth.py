"""C 端用户注册、登录、令牌轮换、登出与改密 REST API 路由。

Usage:
    from app.api.v1.auth import router as auth_router
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import extract_request_id
from app.core.database import get_async_db
from app.core.errors import UnauthorizedException
from app.core.rate_limit import RateLimitDependency
from app.core.response import ApiResponse, ok
from app.core.security import decode_client_access_token, get_current_user, http_bearer
from app.models.user import User
from app.schemas.auth import (
    AuthTokenData,
    ChangePasswordRequest,
    LoginRequest,
    LogoutData,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterRequest,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def _request_id(request: Request) -> str | None:
    """提取请求链路追踪 ID, 空值归一为 None。"""
    rid = extract_request_id(request)
    return rid or None


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[AuthTokenData],
    dependencies=[Depends(RateLimitDependency("auth:register", 5, 300))],
    summary="C 端邮箱注册",
)
async def register(
    request: Request,
    payload: RegisterRequest,
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[AuthTokenData]:
    """注册 C 端账号、初始化双币钱包并发放注册与邀请星元奖励。"""
    data = await AuthService.register_user(db, payload, request_ctx=request)
    return ok(data=data, message="注册成功", request_id=_request_id(request))


@router.post(
    "/login",
    response_model=ApiResponse[AuthTokenData],
    dependencies=[Depends(RateLimitDependency("auth:login", 10, 60))],
    summary="C 端邮箱密码登录",
)
async def login(
    request: Request,
    payload: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[AuthTokenData]:
    """校验邮箱密码并签发 C 端 Access + Refresh 双令牌。"""
    data = await AuthService.login_user(db, payload, request_ctx=request)
    return ok(data=data, message="登录成功", request_id=_request_id(request))


@router.post(
    "/refresh",
    response_model=ApiResponse[AuthTokenData],
    dependencies=[Depends(RateLimitDependency("auth:refresh", 30, 60))],
    summary="刷新 C 端双令牌",
)
async def refresh_token(
    request: Request,
    payload: RefreshTokenRequest,
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[AuthTokenData]:
    """轮换 Refresh Token 并签发新 Access Token, 命中重放立即吊销整族会话。"""
    data = await AuthService.refresh_access_token(db, payload, request_ctx=request)
    return ok(data=data, message="令牌刷新成功", request_id=_request_id(request))


@router.post(
    "/logout",
    response_model=ApiResponse[LogoutData],
    summary="C 端安全登出",
)
async def logout(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    auth: Annotated[HTTPAuthorizationCredentials | None, Depends(http_bearer)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
    payload: Annotated[LogoutRequest, Body(default_factory=LogoutRequest)],
) -> ApiResponse[LogoutData]:
    """吊销当前 Access Token jti 与可选传入的 Refresh Token。"""
    if auth is None or not auth.credentials:
        raise UnauthorizedException("未提供有效的 Bearer 访问令牌")
    token_payload = decode_client_access_token(auth.credentials)
    data = await AuthService.logout_user(
        db,
        user=current_user,
        access_jti=token_payload.jti,
        access_exp=token_payload.exp,
        refresh_token=payload.refresh_token,
        request_ctx=request,
    )
    return ok(data=data, message="已安全登出", request_id=_request_id(request))


@router.post(
    "/change-password",
    response_model=ApiResponse[LogoutData],
    summary="修改当前用户密码",
)
async def change_password(
    request: Request,
    payload: ChangePasswordRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    auth: Annotated[HTTPAuthorizationCredentials | None, Depends(http_bearer)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[LogoutData]:
    """校验旧密码后更新哈希、递增 token_version 并吊销全端旧令牌。"""
    access_jti: str | None = None
    access_exp: int | None = None
    if auth is not None and auth.credentials:
        token_payload = decode_client_access_token(auth.credentials)
        access_jti = token_payload.jti
        access_exp = token_payload.exp

    data = await AuthService.change_password(
        db,
        user=current_user,
        request=payload,
        access_jti=access_jti,
        access_exp=access_exp,
        request_ctx=request,
    )
    return ok(data=data, message="密码已修改, 请重新登录", request_id=_request_id(request))


__all__ = ["router"]
