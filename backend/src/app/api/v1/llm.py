"""C 端公开 LLM 模型目录与实时透明运行指标 REST API 路由。

严禁向 C 端返回渠道加密密钥、脱敏密钥、内网地址或自定义出站请求头。

Usage:
    from app.api.v1.llm import router as llm_router
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import extract_request_id
from app.core.database import get_async_db
from app.core.response import ApiResponse, ok
from app.schemas.llm import PublicLLMModelListData
from app.services.llm.provider_service import list_public_models

router = APIRouter(prefix="/llm", tags=["llm"])


def _request_id(request: Request) -> str | None:
    """提取链路追踪 ID, 空串归一为 ``None``。"""
    rid = extract_request_id(request)
    return rid or None


@router.get(
    "/models",
    response_model=ApiResponse[PublicLLMModelListData],
    summary="查询 C 端公开可用 LLM 模型目录与实时透明指标",
)
async def get_public_llm_models(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[PublicLLMModelListData]:
    """返回启用中公开模型的计费规格、能力标记及近期 TTFT / 成功率 / 截断率 / 负载水位。"""
    data = await list_public_models(db)
    return ok(data=data, request_id=_request_id(request))


__all__ = ["router"]
