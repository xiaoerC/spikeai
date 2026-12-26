"""管理后台加密 LLM 渠道治理、规范化模型目录与实时测试沙箱服务。

安全与工程边界:
- LLM 渠道 ``base_url`` 保存、探活与沙箱外呼均强制经 ``network_guard`` 防 SSRF 与防重定向绕过;
- 渠道凭据一律经 ``MultiFernet`` 加密存储与零停机轮换, 响应与审计日志绝不暴露明文或密文;
- 探活仅允许使用数据库已落库 ``provider.base_url``, 严禁外部请求覆写目标基址。

Usage:
    from app.services import admin_llm_service
"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime
from typing import Any, Literal, cast

import httpx
from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.sql.elements import ColumnElement

from app.core.audit import record_audit_log
from app.core.crypto import decrypt_secret, encrypt_secret, mask_secret, rotate_secret
from app.core.errors import (
    BadRequestException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
    UpstreamUnavailableException,
)
from app.core.network_guard import build_safe_redirect_hook, validate_outbound_url_async
from app.models.admin import AdminUser
from app.models.llm import LLMModel, LLMProvider
from app.models.tavern import TavernPreset
from app.schemas import admin_ops as s

type AuditStatus = Literal["success", "denied", "failed"]


def _d(v: object) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _lst(v: object) -> list[Any]:
    return v if isinstance(v, list) else []


def _int_val(val: object) -> int:
    return 0 if isinstance(val, bool) or not isinstance(val, (int, float)) else max(0, int(val))


async def _finish_audit(
    db: AsyncSession, operator: AdminUser, action: str, rtype: str, rid: str,
    detail: dict[str, Any], request: Request | None, status: AuditStatus = "success",
) -> None:
    """刷新当前会话变更、写入脱敏审计日志并原子提交事务。"""
    await db.flush()
    await record_audit_log(
        db, actor_type="admin", actor_id=operator.id, actor_name=operator.username, action=action,
        resource_type=rtype, resource_id=rid, status=status, detail=detail, request=request,
    )
    await db.commit()


def _safe_http_client(timeout: float, allow_local: bool) -> httpx.AsyncClient:
    """构造挂载 SSRF 重定向拦截钩子的异步 HTTP 客户端。"""
    return httpx.AsyncClient(
        timeout=httpx.Timeout(timeout), follow_redirects=True,
        event_hooks={"response": [build_safe_redirect_hook(allow_local_ollama=allow_local)]},
    )


def _provider_to_out(p: LLMProvider, model_count: int = 0) -> s.AdminLLMProviderOut:
    """将渠道实体转换为仅含掩码与布尔状态的安全输出模型。"""
    return s.AdminLLMProviderOut.model_validate(p).model_copy(update={
        "api_key_masked": p.api_key_masked or "", "has_api_key": bool(p.encrypted_api_key),
        "custom_headers_json": dict(p.custom_headers_json or {}), "model_count": model_count,
    })


def _model_to_out(model: LLMModel, provider: LLMProvider | None = None) -> s.AdminLLMModelOut:
    """将规范化模型实体与所属渠道摘要组装为后台输出模型。"""
    prov = provider if provider is not None else model.provider
    ptype = cast(s.ProviderType, prov.provider_type) if prov is not None else None
    return s.AdminLLMModelOut.model_validate(model).model_copy(
        update={"provider_name": prov.name if prov is not None else None, "provider_type": ptype}
    )


async def _get_provider(db: AsyncSession, provider_id: uuid.UUID) -> LLMProvider:
    q = select(LLMProvider).where(LLMProvider.id == provider_id)
    if (prov := (await db.execute(q)).scalar_one_or_none()) is None:
        raise NotFoundException("LLM 渠道不存在", details={"provider_id": str(provider_id)})
    return prov


def _outbound_headers(provider: LLMProvider, api_key: str) -> dict[str, str]:
    headers = {str(k): str(v) for k, v in (provider.custom_headers_json or {}).items()}
    if provider.provider_type == "anthropic":
        headers.setdefault("anthropic-version", "2023-06-01")
    if not api_key:
        return headers
    if provider.provider_type == "anthropic":
        headers["x-api-key"] = api_key
    elif provider.provider_type == "gemini":
        headers["x-goog-api-key"] = api_key
    else:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def _probe_url(provider: LLMProvider) -> str:
    base = provider.base_url.rstrip("/")
    if provider.provider_type == "ollama":
        return f"{base}/api/tags"
    if provider.provider_type == "anthropic" and not base.endswith("/v1"):
        return f"{base}/v1/models"
    return f"{base}/models"


def _sandbox_request(
    prov: LLMProvider, model: LLMModel, payload: s.AdminLLMSandboxChatRequest, api_key: str
) -> tuple[str, dict[str, str], dict[str, Any]]:
    base, headers = prov.base_url.rstrip("/"), _outbound_headers(prov, api_key)
    max_tok, sys_p = min(payload.max_tokens, model.max_output_tokens), payload.system_prompt.strip()
    msgs = ([{"role": "system", "content": sys_p}] if sys_p else []) + [
        {"role": "user", "content": payload.prompt}
    ]
    if prov.provider_type == "anthropic":
        url = f"{base}/messages" if base.endswith("/v1") else f"{base}/v1/messages"
        return url, headers, {
            "model": model.model_key, "max_tokens": max_tok, "temperature": payload.temperature,
            "messages": [{"role": "user", "content": payload.prompt}],
            **({"system": sys_p} if sys_p else {}),
        }
    if prov.provider_type == "gemini":
        return f"{base}/models/{model.model_key}:generateContent", headers, {
            "contents": [{"role": "user", "parts": [{"text": payload.prompt}]}],
            "generationConfig": {"temperature": payload.temperature, "maxOutputTokens": max_tok},
            **({"systemInstruction": {"parts": [{"text": sys_p}]}} if sys_p else {}),
        }
    if prov.provider_type == "ollama":
        return f"{base}/api/chat", headers, {
            "model": model.model_key, "messages": msgs, "stream": False,
            "options": {"temperature": payload.temperature, "num_predict": max_tok},
        }
    return f"{base}/chat/completions", headers, {
        "model": model.model_key, "messages": msgs,
        "temperature": payload.temperature, "max_tokens": max_tok,
    }


def _parse_sandbox_json(provider_type: str, data: dict[str, Any]) -> tuple[str, str, str, int, int]:
    if provider_type == "anthropic":
        u = _d(data.get("usage"))
        reply = "".join(str(_d(b).get("text") or "") for b in _lst(data.get("content")))
        return (reply, "", str(data.get("stop_reason") or ""),
                _int_val(u.get("input_tokens")), _int_val(u.get("output_tokens")))
    if provider_type == "gemini":
        cands = _lst(data.get("candidates"))
        first, m = (_d(cands[0]) if cands else {}), _d(data.get("usageMetadata"))
        parts = _lst(_d(first.get("content")).get("parts"))
        return ("".join(str(_d(p).get("text") or "") for p in parts), "",
                str(first.get("finishReason") or ""),
                _int_val(m.get("promptTokenCount")), _int_val(m.get("candidatesTokenCount")))
    if provider_type == "ollama":
        msg = _d(data.get("message"))
        return (str(msg.get("content") or ""), "", str(data.get("done_reason") or "stop"),
                _int_val(data.get("prompt_eval_count")), _int_val(data.get("eval_count")))
    choices = _lst(data.get("choices"))
    first = _d(choices[0]) if choices else {}
    msg, u = _d(first.get("message")), _d(data.get("usage"))
    return (str(msg.get("content") or ""), str(msg.get("reasoning_content") or ""),
            str(first.get("finish_reason") or ""),
            _int_val(u.get("prompt_tokens")), _int_val(u.get("completion_tokens")))


async def list_llm_providers(
    db: AsyncSession, *, provider_type: str | None = None, is_active: bool | None = None
) -> list[s.AdminLLMProviderOut]:
    """查询全站加密 LLM 渠道列表及下属模型数 (绝不返回明文或密文 API Key)。"""
    filters: list[ColumnElement[bool]] = []
    if provider_type:
        filters.append(LLMProvider.provider_type == provider_type)
    if is_active is not None:
        filters.append(LLMProvider.is_active.is_(is_active))
    cnt_sq = select(
        LLMModel.provider_id.label("pid"), func.count(LLMModel.id).label("cnt")
    ).group_by(LLMModel.provider_id).subquery()
    stmt = select(LLMProvider, func.coalesce(cnt_sq.c.cnt, 0)).outerjoin(
        cnt_sq, cnt_sq.c.pid == LLMProvider.id
    ).where(*filters).order_by(LLMProvider.priority.asc(), LLMProvider.created_at.desc())
    return [_provider_to_out(p, int(c or 0)) for p, c in (await db.execute(stmt)).all()]


async def create_llm_provider(
    db: AsyncSession, *, operator: AdminUser, payload: s.AdminLLMProviderCreateRequest,
    request: Request | None = None,
) -> s.AdminLLMProviderOut:
    """创建加密 LLM 渠道: 先经 SSRF 校验, 再经 MultiFernet 加密落库并记审计。"""
    dup_q = select(LLMProvider).where(LLMProvider.name == payload.name)
    if (await db.execute(dup_q)).scalar_one_or_none() is not None:
        raise ConflictException("渠道名称已存在", details={"name": payload.name})
    allow_local = payload.provider_type == "ollama" and payload.allow_local_ollama
    safe_url = await validate_outbound_url_async(payload.base_url, allow_local_ollama=allow_local)
    encrypted = encrypt_secret(payload.api_key) if payload.api_key else ""
    masked = mask_secret(payload.api_key) if payload.api_key else ""
    prov = LLMProvider(
        name=payload.name, provider_type=payload.provider_type, base_url=safe_url,
        encrypted_api_key=encrypted, api_key_masked=masked,
        custom_headers_json=dict(payload.custom_headers_json),
        timeout_seconds=payload.timeout_seconds, allow_local_ollama=payload.allow_local_ollama,
        is_active=payload.is_active, priority=payload.priority, last_health_status="unknown",
    )
    db.add(prov)
    await db.flush()
    await _finish_audit(
        db, operator, "admin:llm:provider:create", "llm_provider", str(prov.id),
        {"name": prov.name, "provider_type": prov.provider_type, "base_url": prov.base_url,
         "has_key": bool(encrypted), "key_masked": masked}, request,
    )
    return _provider_to_out(prov, 0)


async def update_llm_provider(
    db: AsyncSession, *, operator: AdminUser, provider_id: uuid.UUID,
    payload: s.AdminLLMProviderUpdateRequest, request: Request | None = None,
) -> s.AdminLLMProviderOut:
    """更新加密 LLM 渠道: 复检 SSRF 策略, 仅显式传入新密钥或清空时变更密文。"""
    prov = await _get_provider(db, provider_id)
    if payload.name is not None and payload.name != prov.name:
        dup_q = select(LLMProvider).where(
            LLMProvider.name == payload.name, LLMProvider.id != prov.id
        )
        if (await db.execute(dup_q)).scalar_one_or_none() is not None:
            raise ConflictException("渠道名称已存在", details={"name": payload.name})
        prov.name = payload.name

    eff_type = payload.provider_type or prov.provider_type
    eff_url = payload.base_url or prov.base_url
    if payload.allow_local_ollama is not None:
        eff_local = payload.allow_local_ollama
    else:
        eff_local = prov.allow_local_ollama
    prov.base_url = await validate_outbound_url_async(
        eff_url, allow_local_ollama=(eff_type == "ollama" and eff_local)
    )
    prov.provider_type, prov.allow_local_ollama = eff_type, eff_local

    key_updated = False
    if payload.clear_api_key:
        prov.encrypted_api_key, prov.api_key_masked, key_updated = "", "", True
    elif payload.api_key:
        prov.encrypted_api_key = encrypt_secret(payload.api_key)
        prov.api_key_masked, key_updated = mask_secret(payload.api_key), True
    for field in ("custom_headers_json", "timeout_seconds", "is_active", "priority"):
        if (val := getattr(payload, field)) is not None:
            setattr(prov, field, dict(val) if field == "custom_headers_json" else val)
    await _finish_audit(
        db, operator, "admin:llm:provider:update", "llm_provider", str(prov.id),
        {"name": prov.name, "fields": sorted(payload.model_fields_set - {"api_key"}),
         "key_updated": key_updated}, request,
    )
    cnt_q = select(func.count(LLMModel.id)).where(LLMModel.provider_id == prov.id)
    return _provider_to_out(prov, int((await db.execute(cnt_q)).scalar_one() or 0))


async def delete_llm_provider(
    db: AsyncSession, *, operator: AdminUser, provider_id: uuid.UUID,
    request: Request | None = None,
) -> s.AdminOpsActionAck:
    """删除 LLM 渠道及其级联模型并记录审计日志。"""
    prov = await _get_provider(db, provider_id)
    name = prov.name
    await db.delete(prov)
    await _finish_audit(
        db, operator, "admin:llm:provider:delete", "llm_provider",
        str(provider_id), {"name": name}, request,
    )
    return s.AdminOpsActionAck(affected_id=provider_id, detail=f"渠道 {name} 已删除")


async def rotate_all_provider_keys(
    db: AsyncSession, *, operator: AdminUser, request: Request | None = None
) -> s.AdminLLMKeyRotationOut:
    """使用 ``MultiFernet.rotate`` 零停机批量轮换全站渠道密文至当前首密钥。"""
    stmt = select(LLMProvider).order_by(LLMProvider.id.asc()).with_for_update()
    providers = list((await db.execute(stmt)).scalars().all())
    rotated = 0
    for prov in providers:
        if prov.encrypted_api_key:
            prov.encrypted_api_key = rotate_secret(prov.encrypted_api_key)
            rotated += 1
    skipped, now = len(providers) - rotated, datetime.now(UTC)
    detail = {"total_providers": len(providers), "rotated_count": rotated, "skipped_count": skipped}
    await _finish_audit(
        db, operator, "admin:llm:provider:rotate_keys", "llm_provider", "all", detail, request
    )
    return s.AdminLLMKeyRotationOut(
        total_providers=len(providers), rotated_count=rotated, skipped_count=skipped, rotated_at=now
    )


async def probe_llm_provider(
    db: AsyncSession, *, operator: AdminUser, provider_id: uuid.UUID,
    request: Request | None = None,
) -> s.AdminLLMProbeOut:
    """仅向数据库既有渠道地址发起防 SSRF 重定向保护探活, 严禁覆写目标基址。"""
    prov = await _get_provider(db, provider_id)
    allow_local = prov.provider_type == "ollama" and prov.allow_local_ollama
    await validate_outbound_url_async(prov.base_url, allow_local_ollama=allow_local)
    api_key = decrypt_secret(prov.encrypted_api_key) if prov.encrypted_api_key else ""
    started, http_status = time.perf_counter(), None
    health: s.HealthStatus = "down"
    audit_st: AuditStatus = "success"
    try:
        async with _safe_http_client(min(float(prov.timeout_seconds), 15.0), allow_local) as client:
            resp = await client.get(_probe_url(prov), headers=_outbound_headers(prov, api_key))
        http_status = resp.status_code
        if 200 <= http_status < 300:
            health, detail_msg = "healthy", f"HTTP {http_status} 渠道连通正常"
        elif 400 <= http_status < 500:
            health, detail_msg = "degraded", f"上游返回 HTTP {http_status}, 请检查鉴权或路径"
        else:
            health, audit_st, detail_msg = "down", "failed", f"上游返回 HTTP {http_status}"
    except ForbiddenException:
        prov.last_health_status, prov.last_health_checked_at = "down", datetime.now(UTC)
        await _finish_audit(
            db, operator, "admin:llm:provider:probe", "llm_provider", str(prov.id),
            {"name": prov.name, "reason": "ssrf_redirect_blocked"}, request, "denied",
        )
        raise
    except httpx.HTTPError as exc:
        health, audit_st, detail_msg = "down", "failed", f"探活网络异常: {type(exc).__name__}"

    latency_ms, checked_at = max(0, int((time.perf_counter() - started) * 1000)), datetime.now(UTC)
    prov.last_health_status, prov.last_health_checked_at = health, checked_at
    await _finish_audit(
        db, operator, "admin:llm:provider:probe", "llm_provider", str(prov.id),
        {"name": prov.name, "health_status": health, "http_status": http_status}, request, audit_st,
    )
    return s.AdminLLMProbeOut(
        provider_id=prov.id, provider_name=prov.name, health_status=health,
        http_status=http_status, latency_ms=latency_ms, detail=detail_msg, checked_at=checked_at,
    )


async def list_llm_models(
    db: AsyncSession, *, provider_id: uuid.UUID | None = None, tier: str | None = None,
    is_enabled: bool | None = None, is_public: bool | None = None,
) -> list[s.AdminLLMModelOut]:
    """查询规范化 LLM 模型目录 (预加载渠道, 零 N+1)。"""
    filters = [c for c in (
        LLMModel.provider_id == provider_id if provider_id is not None else None,
        LLMModel.tier == tier if tier else None,
        LLMModel.is_enabled.is_(is_enabled) if is_enabled is not None else None,
        LLMModel.is_public.is_(is_public) if is_public is not None else None,
    ) if c is not None]
    stmt = select(LLMModel).options(selectinload(LLMModel.provider)).where(*filters)
    stmt = stmt.order_by(LLMModel.sort_order.asc(), LLMModel.created_at.desc())
    return [_model_to_out(m) for m in (await db.execute(stmt)).scalars().all()]


async def _ensure_system_preset(db: AsyncSession, preset_id: uuid.UUID | None) -> None:
    if preset_id is None:
        return
    q = select(TavernPreset).where(TavernPreset.id == preset_id)
    if (preset := (await db.execute(q)).scalar_one_or_none()) is None:
        raise NotFoundException("默认绑定的酒馆预设不存在", details={"preset_id": str(preset_id)})
    if preset.scope != "system":
        raise BadRequestException("模型仅可绑定系统级酒馆预设")


async def create_llm_model(
    db: AsyncSession, *, operator: AdminUser, payload: s.AdminLLMModelCreateRequest,
    request: Request | None = None,
) -> s.AdminLLMModelOut:
    """新增规范化 LLM 模型目录项并记录审计日志。"""
    prov = await _get_provider(db, payload.provider_id)
    await _ensure_system_preset(db, payload.default_preset_id)
    dup_q = select(LLMModel).where(
        LLMModel.provider_id == payload.provider_id, LLMModel.model_key == payload.model_key
    )
    if (await db.execute(dup_q)).scalar_one_or_none() is not None:
        raise ConflictException("该渠道已存在同名模型", details={"model_key": payload.model_key})
    model = LLMModel(**payload.model_dump())
    db.add(model)
    await db.flush()
    await _finish_audit(
        db, operator, "admin:llm:model:create", "llm_model", str(model.id),
        {"provider_id": str(prov.id), "model_key": model.model_key}, request,
    )
    return _model_to_out(model, prov)


async def update_llm_model(
    db: AsyncSession, *, operator: AdminUser, model_id: uuid.UUID,
    payload: s.AdminLLMModelUpdateRequest, request: Request | None = None,
) -> s.AdminLLMModelOut:
    """更新规范化 LLM 模型定价、能力标记与可见性并记录审计日志。"""
    stmt = select(LLMModel).options(selectinload(LLMModel.provider)).where(LLMModel.id == model_id)
    model = (await db.execute(stmt)).scalar_one_or_none()
    if model is None:
        raise NotFoundException("LLM 模型不存在", details={"model_id": str(model_id)})
    prov: LLMProvider | None = model.provider
    if payload.provider_id is not None and payload.provider_id != model.provider_id:
        prov = await _get_provider(db, payload.provider_id)
    if "default_preset_id" in payload.model_fields_set:
        await _ensure_system_preset(db, payload.default_preset_id)

    eff_pid = payload.provider_id or model.provider_id
    eff_key = payload.model_key or model.model_key
    if eff_pid != model.provider_id or eff_key != model.model_key:
        dup_q = select(LLMModel).where(
            LLMModel.provider_id == eff_pid, LLMModel.model_key == eff_key, LLMModel.id != model.id
        )
        if (await db.execute(dup_q)).scalar_one_or_none() is not None:
            raise ConflictException("目标渠道已存在相同 model_key", details={"model_key": eff_key})
    for field in payload.model_fields_set:
        val = getattr(payload, field)
        if field == "default_preset_id" or val is not None:
            setattr(model, field, val)
    await _finish_audit(
        db, operator, "admin:llm:model:update", "llm_model", str(model.id),
        {"model_key": model.model_key, "fields": sorted(payload.model_fields_set)}, request,
    )
    return _model_to_out(model, prov)


async def delete_llm_model(
    db: AsyncSession, *, operator: AdminUser, model_id: uuid.UUID,
    request: Request | None = None,
) -> s.AdminOpsActionAck:
    """删除规范化模型目录项并记录审计日志。"""
    model = (await db.execute(select(LLMModel).where(LLMModel.id == model_id))).scalar_one_or_none()
    if model is None:
        raise NotFoundException("LLM 模型不存在", details={"model_id": str(model_id)})
    key = model.model_key
    await db.delete(model)
    await _finish_audit(
        db, operator, "admin:llm:model:delete", "llm_model", str(model_id),
        {"model_key": key}, request,
    )
    return s.AdminOpsActionAck(affected_id=model_id, detail=f"模型 {key} 已删除")


async def run_llm_sandbox_chat(
    db: AsyncSession, *, operator: AdminUser, payload: s.AdminLLMSandboxChatRequest,
    request: Request | None = None,
) -> s.AdminLLMSandboxChatOut:
    """后台真实模型单轮测试沙箱: 经 network_guard + MultiFernet 解密外呼并记录审计。"""
    stmt = select(LLMModel).options(selectinload(LLMModel.provider)).where(
        LLMModel.id == payload.model_id
    )
    model = (await db.execute(stmt)).scalar_one_or_none()
    if model is None or model.provider is None:
        raise NotFoundException("目标模型或渠道不存在", details={"model_id": str(payload.model_id)})
    prov = model.provider
    if not prov.is_active:
        raise BadRequestException("目标模型所属渠道当前已停用")

    async def _audit(detail: dict[str, Any], st: AuditStatus = "success") -> None:
        await _finish_audit(
            db, operator, "admin:llm:sandbox:chat", "llm_model", str(model.id), detail, request, st
        )

    allow_local = prov.provider_type == "ollama" and prov.allow_local_ollama
    await validate_outbound_url_async(prov.base_url, allow_local_ollama=allow_local)
    api_key = decrypt_secret(prov.encrypted_api_key) if prov.encrypted_api_key else ""
    url, headers, body = _sandbox_request(prov, model, payload, api_key)
    started = time.perf_counter()
    try:
        async with _safe_http_client(float(prov.timeout_seconds), allow_local) as client:
            resp = await client.post(url, headers=headers, json=body)
    except ForbiddenException:
        await _audit({"model_key": model.model_key, "reason": "ssrf_redirect_blocked"}, "denied")
        raise
    except httpx.HTTPError as exc:
        await _audit({"model_key": model.model_key, "error": type(exc).__name__}, "failed")
        raise UpstreamUnavailableException(f"上游模型调用失败: {type(exc).__name__}") from exc

    latency_ms = max(0, int((time.perf_counter() - started) * 1000))
    if resp.status_code >= 400:
        await _audit({"model_key": model.model_key, "http_status": resp.status_code}, "failed")
        raise UpstreamUnavailableException(
            f"上游返回异常 HTTP {resp.status_code}", details={"http_status": resp.status_code}
        )
    try:
        raw_json = resp.json()
    except ValueError as exc:
        raise UpstreamUnavailableException("上游模型返回非 JSON 载荷") from exc
    if not isinstance(raw_json, dict):
        raise UpstreamUnavailableException("上游模型返回数据结构异常")
    reply, reasoning, finish, in_tok, out_tok = _parse_sandbox_json(prov.provider_type, raw_json)
    await _audit({"provider_id": str(prov.id), "model_key": model.model_key,
                  "latency_ms": latency_ms, "input_tokens": in_tok, "output_tokens": out_tok})
    return s.AdminLLMSandboxChatOut(
        model_id=model.id, model_key=model.model_key, provider_id=prov.id,
        provider_type=cast(s.ProviderType, prov.provider_type), reply=reply, reasoning=reasoning,
        finish_reason=finish, latency_ms=latency_ms,
        input_tokens=in_tok, output_tokens=out_tok, total_tokens=in_tok + out_tok,
    )


__all__ = [
    "create_llm_model", "create_llm_provider", "delete_llm_model", "delete_llm_provider",
    "list_llm_models", "list_llm_providers", "probe_llm_provider", "rotate_all_provider_keys",
    "run_llm_sandbox_chat", "update_llm_model", "update_llm_provider",
]
