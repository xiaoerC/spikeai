"""管理后台多协议加密 LLM 渠道、模型目录与真实沙箱路由 (`/api/v1/admin/llm/*`)。

严控 SSRF 防护、MultiFernet 加密落库与脱敏掩码回显、无停机密钥轮换以及禁止探活覆盖目标基址。

Usage:
    from app.api.v1.admin.llm import router
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_db
from app.core.response import ApiResponse, ok
from app.core.security import RequirePermission
from app.models.admin import AdminUser
from app.schemas.admin_ops import (
    AdminLLMKeyRotationOut,
    AdminLLMModelCreateRequest,
    AdminLLMModelOut,
    AdminLLMModelUpdateRequest,
    AdminLLMProbeOut,
    AdminLLMProviderCreateRequest,
    AdminLLMProviderOut,
    AdminLLMProviderUpdateRequest,
    AdminLLMSandboxChatOut,
    AdminLLMSandboxChatRequest,
    AdminOpsActionAck,
    ModelTier,
    ProviderType,
)
from app.services import admin_llm_service

router = APIRouter(prefix="/llm", tags=["admin-llm"])


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


@router.get(
    "/providers",
    response_model=ApiResponse[list[AdminLLMProviderOut]],
    summary="查询全站加密 LLM 渠道列表 (仅含脱敏掩码)",
)
async def list_providers(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:llm:read"))],
    provider_type: Annotated[ProviderType | None, Query()] = None,
    is_active: Annotated[bool | None, Query()] = None,
) -> ApiResponse[list[AdminLLMProviderOut]]:
    """查询 LLM 渠道清单与模型计数, 绝不返回明文或密文 API Key。"""
    data = await admin_llm_service.list_llm_providers(
        db,
        provider_type=provider_type,
        is_active=is_active,
    )
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "/providers",
    response_model=ApiResponse[AdminLLMProviderOut],
    status_code=status.HTTP_201_CREATED,
    summary="新增加密 LLM 渠道",
)
async def create_provider(
    payload: AdminLLMProviderCreateRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:llm:write"))],
) -> ApiResponse[AdminLLMProviderOut]:
    """经 network_guard 校验基址并以 MultiFernet 加密保存 API Key。"""
    data = await admin_llm_service.create_llm_provider(
        db,
        operator=operator,
        payload=payload,
        request=request,
    )
    return ok(data=data, message="模型渠道创建成功", request_id=_request_id(request))


@router.post(
    "/providers/rotate-keys",
    response_model=ApiResponse[AdminLLMKeyRotationOut],
    summary="零停机批量轮换全站渠道 API Key 密文",
)
async def rotate_provider_keys(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:llm:write"))],
) -> ApiResponse[AdminLLMKeyRotationOut]:
    """使用 MultiFernet 首密钥重加密全站渠道密文并记录审计日志。"""
    data = await admin_llm_service.rotate_all_provider_keys(
        db,
        operator=operator,
        request=request,
    )
    return ok(data=data, message="渠道密钥轮换完成", request_id=_request_id(request))


@router.put(
    "/providers/{provider_id}",
    response_model=ApiResponse[AdminLLMProviderOut],
    summary="更新加密 LLM 渠道配置",
)
async def update_provider(
    provider_id: uuid.UUID,
    payload: AdminLLMProviderUpdateRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:llm:write"))],
) -> ApiResponse[AdminLLMProviderOut]:
    """更新渠道地址、超时、启用状态或重加密 API Key 并写入审计日志。"""
    data = await admin_llm_service.update_llm_provider(
        db,
        operator=operator,
        provider_id=provider_id,
        payload=payload,
        request=request,
    )
    return ok(data=data, message="模型渠道更新成功", request_id=_request_id(request))


@router.delete(
    "/providers/{provider_id}",
    response_model=ApiResponse[AdminOpsActionAck],
    summary="删除 LLM 渠道",
)
async def delete_provider(
    provider_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:llm:write"))],
) -> ApiResponse[AdminOpsActionAck]:
    """删除渠道及其下属模型目录项并记录审计日志。"""
    data = await admin_llm_service.delete_llm_provider(
        db,
        operator=operator,
        provider_id=provider_id,
        request=request,
    )
    return ok(data=data, message="模型渠道删除成功", request_id=_request_id(request))


@router.post(
    "/providers/{provider_id}/probe",
    response_model=ApiResponse[AdminLLMProbeOut],
    summary="渠道安全连通性探活 (严格仅向已存基址发起)",
)
async def probe_provider(
    provider_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:llm:write"))],
) -> ApiResponse[AdminLLMProbeOut]:
    """向数据库既有渠道地址发起受 SSRF 重定向保护的探活并刷新健康状态。"""
    data = await admin_llm_service.probe_llm_provider(
        db,
        operator=operator,
        provider_id=provider_id,
        request=request,
    )
    return ok(data=data, message="渠道探活完成", request_id=_request_id(request))


@router.get(
    "/models",
    response_model=ApiResponse[list[AdminLLMModelOut]],
    summary="查询规范化 LLM 模型目录",
)
async def list_models(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:llm:read"))],
    provider_id: Annotated[uuid.UUID | None, Query()] = None,
    tier: Annotated[ModelTier | None, Query()] = None,
    is_enabled: Annotated[bool | None, Query()] = None,
    is_public: Annotated[bool | None, Query()] = None,
) -> ApiResponse[list[AdminLLMModelOut]]:
    """按渠道、档位、启用与公开状态筛选规范化模型目录。"""
    data = await admin_llm_service.list_llm_models(
        db,
        provider_id=provider_id,
        tier=tier,
        is_enabled=is_enabled,
        is_public=is_public,
    )
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "/models",
    response_model=ApiResponse[AdminLLMModelOut],
    status_code=status.HTTP_201_CREATED,
    summary="新增规范化 LLM 模型目录项",
)
async def create_model(
    payload: AdminLLMModelCreateRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:llm:write"))],
) -> ApiResponse[AdminLLMModelOut]:
    """创建模型目录配置、双币定价与能力标记并写入审计日志。"""
    data = await admin_llm_service.create_llm_model(
        db,
        operator=operator,
        payload=payload,
        request=request,
    )
    return ok(data=data, message="模型创建成功", request_id=_request_id(request))


@router.put(
    "/models/{model_id}",
    response_model=ApiResponse[AdminLLMModelOut],
    summary="更新规范化 LLM 模型配置",
)
async def update_model(
    model_id: uuid.UUID,
    payload: AdminLLMModelUpdateRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:llm:write"))],
) -> ApiResponse[AdminLLMModelOut]:
    """更新模型计费、能力标记、默认预设与上下线状态并写入审计日志。"""
    data = await admin_llm_service.update_llm_model(
        db,
        operator=operator,
        model_id=model_id,
        payload=payload,
        request=request,
    )
    return ok(data=data, message="模型更新成功", request_id=_request_id(request))


@router.delete(
    "/models/{model_id}",
    response_model=ApiResponse[AdminOpsActionAck],
    summary="删除规范化 LLM 模型",
)
async def delete_model(
    model_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:llm:write"))],
) -> ApiResponse[AdminOpsActionAck]:
    """删除模型目录项并记录审计日志。"""
    data = await admin_llm_service.delete_llm_model(
        db,
        operator=operator,
        model_id=model_id,
        request=request,
    )
    return ok(data=data, message="模型删除成功", request_id=_request_id(request))


@router.post(
    "/sandbox/chat",
    response_model=ApiResponse[AdminLLMSandboxChatOut],
    summary="后台模型真实单轮对话测试沙箱",
)
async def sandbox_chat(
    payload: AdminLLMSandboxChatRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:llm:write"))],
) -> ApiResponse[AdminLLMSandboxChatOut]:
    """解密渠道凭据并经 network_guard 向真实上游模型发起单轮测试请求。"""
    data = await admin_llm_service.run_llm_sandbox_chat(
        db,
        operator=operator,
        payload=payload,
        request=request,
    )
    return ok(data=data, message="沙箱对话测试完成", request_id=_request_id(request))


__all__ = ["router"]
