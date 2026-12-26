"""管理后台 `/api/v1/admin` 聚合路由包。

统一挂载后台认证、动态 RBAC、财务治理、不可篡改审计、仪表盘总览、
C 端用户治理、角色卡审核、分支感知对话运维、加密 LLM 渠道治理及酒馆世界书风控端点。

Usage:
    from app.api.v1.admin import admin_router
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.admin.audit import router as audit_router
from app.api.v1.admin.auth import router as auth_router
from app.api.v1.admin.c_user import router as c_user_router
from app.api.v1.admin.character import router as character_router
from app.api.v1.admin.chat_ops import router as chat_ops_router
from app.api.v1.admin.dashboard import router as dashboard_router
from app.api.v1.admin.finance import router as finance_router
from app.api.v1.admin.llm import router as llm_router
from app.api.v1.admin.rbac import router as rbac_router
from app.api.v1.admin.tavern import router as tavern_router

admin_router = APIRouter(prefix="/admin")
admin_router.include_router(auth_router)
admin_router.include_router(dashboard_router)
admin_router.include_router(rbac_router)
admin_router.include_router(c_user_router)
admin_router.include_router(character_router)
admin_router.include_router(chat_ops_router)
admin_router.include_router(finance_router)
admin_router.include_router(llm_router)
admin_router.include_router(tavern_router)
admin_router.include_router(audit_router)

__all__ = ["admin_router"]
