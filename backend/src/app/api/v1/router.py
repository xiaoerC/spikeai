"""API v1 聚合路由注册入口。

Usage:
    from app.api.v1.router import api_v1_router

    app.include_router(api_v1_router)
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.health import router as health_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)

__all__ = ["api_v1_router"]
