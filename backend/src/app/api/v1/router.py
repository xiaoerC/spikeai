"""API v1 聚合路由注册入口。

统一挂载 C 端探针、认证、资料、CSO 钱包、角色卡、流式上传代理、单轨世界书、
Mod 矩阵、公开 LLM 目录、酒馆预设、TTS 合成、三段短事务 SSE 对话及管理后台隔离路由。

Usage:
    from app.api.v1.router import api_v1_router

    app.include_router(api_v1_router)
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.admin import admin_router
from app.api.v1.auth import router as auth_router
from app.api.v1.character import router as character_router
from app.api.v1.chat import router as chat_router
from app.api.v1.community import router as community_router
from app.api.v1.health import router as health_router
from app.api.v1.llm import router as llm_router
from app.api.v1.mod import router as mod_router
from app.api.v1.tavern import router as tavern_router
from app.api.v1.tts import router as tts_router
from app.api.v1.upload import router as upload_router
from app.api.v1.user import router as user_router
from app.api.v1.wallet import router as wallet_router
from app.api.v1.world_book import router as world_book_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(user_router)
api_v1_router.include_router(wallet_router)
api_v1_router.include_router(character_router)
api_v1_router.include_router(community_router)
api_v1_router.include_router(upload_router)
api_v1_router.include_router(world_book_router)
api_v1_router.include_router(mod_router)
api_v1_router.include_router(llm_router)
api_v1_router.include_router(tavern_router)
api_v1_router.include_router(tts_router)
api_v1_router.include_router(chat_router)
api_v1_router.include_router(admin_router)

__all__ = ["api_v1_router"]
