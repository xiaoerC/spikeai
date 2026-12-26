"""API v1 聚合路由注册入口。

Usage:
    from app.api.v1.router import api_v1_router

    app.include_router(api_v1_router)
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.admin import admin_router
from app.api.v1.auth import router as auth_router
from app.api.v1.health import router as health_router
from app.api.v1.user import router as user_router
from app.api.v1.wallet import router as wallet_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(user_router)
api_v1_router.include_router(wallet_router)
api_v1_router.include_router(admin_router)

__all__ = ["api_v1_router"]
