"""LLM 公开模型目录装配与渠道安全探活服务。

核心安全红线:
探活/测试连接时, 若客户端传入的新 ``base_url`` 与数据库中既有渠道保存的 ``base_url`` 不一致
且未同时提供新 ``api_key``, 严禁解密复用数据库中的已存密文, 杜绝利用改址探活窃取上游密钥。

Usage:
    from app.services.llm.provider_service import list_public_models, validate_provider_probe
"""

from __future__ import annotations

import logging
import time
from typing import Final, cast
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import decrypt_secret
from app.core.errors import BadRequestException, ForbiddenException, NotFoundException
from app.core.network_guard import validate_outbound_url_async
from app.models.llm import LLMModel, LLMProvider
from app.schemas.llm import (
    ModelCurrency,
    ModelTier,
    ProviderHealthStatus,
    ProviderProbeRequest,
    ProviderProbeResult,
    ProviderType,
    PublicLLMModelItem,
    PublicLLMModelListData,
)
from app.services.llm.clients import get_shared_http_client
from app.services.llm.metrics_tracker import get_models_metrics

logger = logging.getLogger(__name__)

_ANTHROPIC_VERSION: Final[str] = "2023-06-01"
_MAX_DISCOVERED_MODELS: Final[int] = 100
_FORBIDDEN_PROBE_HEADERS: Final[frozenset[str]] = frozenset(
    {"host", "content-length", "transfer-encoding", "connection"}
)


def _normalize_url_identity(raw_url: str) -> tuple[str, str, int, str, str]:
    """提取 URL 规范化身份五元组, 用于严格判断探活基址是否发生变更。"""
    parsed = urlsplit(raw_url.strip())
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    port = parsed.port if parsed.port is not None else (443 if scheme == "https" else 80)
    path = parsed.path.rstrip("/")
    return (scheme, host, port, path, parsed.query)


def _build_probe_endpoint(
    provider_type: ProviderType,
    base_url: str,
    api_key: str,
    custom_headers: dict[str, str],
) -> tuple[str, dict[str, str]]:
    """按协议类型构造只读模型发现探活端点与请求头。"""
    base = base_url.rstrip("/")
    headers = {
        key.strip(): val.strip()
        for key, val in custom_headers.items()
        if key.strip() and key.strip().lower() not in _FORBIDDEN_PROBE_HEADERS
    }
    headers["Accept"] = "application/json"

    if provider_type == "openai":
        url = base if base.endswith("/models") else f"{base}/models"
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        return url, headers

    if provider_type == "anthropic":
        if base.endswith("/models"):
            url = base
        elif base.endswith("/v1"):
            url = f"{base}/models"
        else:
            url = f"{base}/v1/models"
        headers["anthropic-version"] = _ANTHROPIC_VERSION
        if api_key:
            headers["x-api-key"] = api_key
        return url, headers

    if provider_type == "gemini":
        url = f"{base}/models" if base.endswith("/v1beta") else f"{base}/v1beta/models"
        if api_key:
            headers["x-goog-api-key"] = api_key
        return url, headers

    url = base if base.endswith("/api/tags") else f"{base}/api/tags"
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return url, headers


def _extract_discovered_models(provider_type: ProviderType, payload: object) -> list[str]:
    """从各协议模型列表响应中提取最多 100 个可用模型 ID。"""
    if not isinstance(payload, dict):
        return []

    found: list[str] = []
    if provider_type in {"openai", "anthropic"}:
        entries = payload.get("data")
        if isinstance(entries, list):
            for entry in entries:
                if isinstance(entry, dict) and isinstance(entry.get("id"), str):
                    found.append(entry["id"])
    elif provider_type == "gemini":
        entries = payload.get("models")
        if isinstance(entries, list):
            for entry in entries:
                if isinstance(entry, dict) and isinstance(entry.get("name"), str):
                    raw_name = entry["name"]
                    found.append(raw_name.removeprefix("models/"))
    else:
        entries = payload.get("models")
        if isinstance(entries, list):
            for entry in entries:
                if isinstance(entry, dict) and isinstance(entry.get("name"), str):
                    found.append(entry["name"])

    return list(dict.fromkeys(found))[:_MAX_DISCOVERED_MODELS]


async def _resolve_probe_api_key(
    db: AsyncSession,
    request: ProviderProbeRequest,
) -> str:
    """解析探活使用的 API Key, 严格阻断修改 ``base_url`` 后复用数据库存量密文。"""
    provided_key = request.api_key.strip() if request.api_key is not None else ""
    if provided_key:
        return provided_key

    if request.provider_id is None:
        if request.provider_type == "ollama":
            return ""
        raise BadRequestException("渠道探活必须提供有效的 API Key")

    provider = await db.get(LLMProvider, request.provider_id)
    if provider is None:
        raise NotFoundException(
            "目标 LLM 渠道不存在",
            details={"provider_id": str(request.provider_id)},
        )

    url_changed = _normalize_url_identity(request.base_url) != _normalize_url_identity(
        provider.base_url
    )
    if url_changed and provider.encrypted_api_key:
        raise ForbiddenException(
            "变更渠道基址时禁止复用已保存的加密密钥, 请同时提供新的 API Key",
            details={"reason": "base_url_changed_secret_reuse_forbidden"},
        )

    if provider.encrypted_api_key:
        return decrypt_secret(provider.encrypted_api_key)
    if request.provider_type == "ollama":
        return ""
    raise BadRequestException("该渠道尚未保存有效密钥, 请先输入 API Key")


async def validate_provider_probe(
    db: AsyncSession,
    request: ProviderProbeRequest,
    *,
    http_client: httpx.AsyncClient | None = None,
) -> ProviderProbeResult:
    """执行防凭据窃取与防 SSRF 的上游 LLM 渠道只读探活检测。"""
    resolved_api_key = await _resolve_probe_api_key(db, request)
    safe_base_url = await validate_outbound_url_async(
        request.base_url,
        allow_local_ollama=request.allow_local_ollama,
    )

    probe_url, headers = _build_probe_endpoint(
        request.provider_type,
        safe_base_url,
        resolved_api_key,
        request.custom_headers,
    )
    client = (
        http_client
        if http_client is not None
        else get_shared_http_client(allow_local_ollama=request.allow_local_ollama)
    )
    timeout = httpx.Timeout(
        connect=min(10.0, float(request.timeout_seconds)),
        read=float(request.timeout_seconds),
        write=10.0,
        pool=10.0,
    )

    started = time.perf_counter()
    try:
        response = await client.get(probe_url, headers=headers, timeout=timeout)
    except ForbiddenException:
        raise
    except httpx.TimeoutException as exc:
        latency_ms = int((time.perf_counter() - started) * 1000)
        logger.warning("LLM 渠道探活超时: type=%s err=%s", request.provider_type, exc)
        return ProviderProbeResult(
            healthy=False,
            health_status="down",
            latency_ms=latency_ms,
            status_code=None,
            discovered_models=[],
            detail="上游渠道探活超时",
        )
    except httpx.HTTPError as exc:
        latency_ms = int((time.perf_counter() - started) * 1000)
        logger.warning("LLM 渠道探活网络异常: type=%s err=%s", request.provider_type, exc)
        return ProviderProbeResult(
            healthy=False,
            health_status="down",
            latency_ms=latency_ms,
            status_code=None,
            discovered_models=[],
            detail="上游渠道网络连接失败",
        )

    latency_ms = int((time.perf_counter() - started) * 1000)
    status_code = response.status_code

    if 200 <= status_code < 300:
        discovered: list[str] = []
        try:
            discovered = _extract_discovered_models(request.provider_type, response.json())
        except ValueError:
            discovered = []
        return ProviderProbeResult(
            healthy=True,
            health_status="healthy",
            latency_ms=latency_ms,
            status_code=status_code,
            discovered_models=discovered,
            detail="渠道连通性校验通过",
        )

    health_status: ProviderHealthStatus = "degraded" if status_code == 429 else "down"
    detail = (
        "上游鉴权失败, 请检查 API Key 与权限"
        if status_code in {401, 403}
        else f"上游返回异常状态码 HTTP {status_code}"
    )
    return ProviderProbeResult(
        healthy=False,
        health_status=health_status,
        latency_ms=latency_ms,
        status_code=status_code,
        discovered_models=[],
        detail=detail,
    )


async def list_public_models(db: AsyncSession) -> PublicLLMModelListData:
    """查询 C 端公开可用模型目录并聚合实时滑动窗口运行指标 (严禁返回任何渠道密钥或地址)。"""
    stmt = (
        select(LLMModel)
        .join(LLMProvider, LLMModel.provider_id == LLMProvider.id)
        .where(
            LLMModel.is_public.is_(True),
            LLMModel.is_enabled.is_(True),
            LLMProvider.is_active.is_(True),
        )
        .order_by(LLMModel.sort_order.asc(), LLMModel.created_at.asc())
    )
    models = list((await db.execute(stmt)).scalars().all())
    metrics_map = await get_models_metrics([model.id for model in models])

    items: list[PublicLLMModelItem] = []
    for model in models:
        snap = metrics_map.get(str(model.id))
        items.append(
            PublicLLMModelItem(
                id=model.id,
                model_key=model.model_key,
                display_name=model.display_name,
                tier=cast(ModelTier, model.tier),
                currency=cast(ModelCurrency, model.currency),
                cost_per_turn=model.cost_per_turn,
                input_price_per_1k=model.input_price_per_1k,
                output_price_per_1k=model.output_price_per_1k,
                context_window=model.context_window,
                max_output_tokens=model.max_output_tokens,
                supports_reasoning=model.supports_reasoning,
                default_preset_id=model.default_preset_id,
                sort_order=model.sort_order,
                ttft_ms=snap.ttft_ms if snap is not None else None,
                success_rate=snap.success_rate if snap is not None else 1.0,
                truncation_rate=snap.truncation_rate if snap is not None else 0.0,
                load_level=snap.load_level if snap is not None else "unknown",
                sample_count=snap.sample_count if snap is not None else 0,
            )
        )

    return PublicLLMModelListData(items=items, total=len(items))


__all__ = ["list_public_models", "validate_provider_probe"]
