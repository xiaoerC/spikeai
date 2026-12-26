"""管理后台 `/api/v1/admin` 聚合路由包。

统一挂载后台认证、动态 RBAC、财务治理与不可篡改审计日志只读查询端点。

Usage:
    from app.api.v1.admin import admin_router
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.admin.audit import router as audit_router
from app.api.v1.admin.auth import router as auth_router
from app.api.v1.admin.finance import router as finance_router
from app.api.v1.admin.rbac import router as rbac_router

admin_router = APIRouter(prefix="/admin")
admin_router.include_router(auth_router)
admin_router.include_router(rbac_router)
admin_router.include_router(finance_router)
admin_router.include_router(audit_router)

__all__ = ["admin_router"]
