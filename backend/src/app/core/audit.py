"""不可篡改审计日志写入与敏感字段递归脱敏工具。

审计记录仅调用 ``db.add()`` 与 ``await db.flush()``, 由调用方业务事务统一原子提交。

Usage:
    from app.core.audit import record_audit_log

    await record_audit_log(
        db,
        actor_type="admin",
        actor_id=admin.id,
        actor_name=admin.username,
        action="admin:channel:update",
        resource_type="llm_channel",
        resource_id=str(channel_id),
        detail={"api_key": "raw-secret", "name": "primary"},
        request=request,
    )
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Final, Literal

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin import AuditLog

_REDACTED_VALUE: Final[str] = "[REDACTED]"
_SENSITIVE_KEY_KEYWORDS: Final[tuple[str, ...]] = (
    "password",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
)

_MAX_ACTOR_NAME_LEN: Final[int] = 128
_MAX_ACTION_LEN: Final[int] = 128
_MAX_RESOURCE_LEN: Final[int] = 64
_MAX_REQUEST_ID_LEN: Final[int] = 64
_MAX_IP_LEN: Final[int] = 64
_MAX_USER_AGENT_LEN: Final[int] = 255


def _is_sensitive_key(key: str) -> bool:
    """判断字典键名是否包含敏感凭据关键词 (大小写与连字符不敏感)。"""
    normalized = key.lower().replace("-", "_")
    return any(keyword in normalized for keyword in _SENSITIVE_KEY_KEYWORDS)


def _sanitize_value(value: Any) -> Any:
    """递归脱敏嵌套字典与列表, 并将常见非原生 JSON 值安全转换为字符串。"""
    if isinstance(value, dict):
        return sanitize_audit_detail(value)
    if isinstance(value, (list, tuple)):
        return [_sanitize_value(item) for item in value]
    if isinstance(value, (uuid.UUID, Decimal)):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def sanitize_audit_detail(detail: dict[str, Any]) -> dict[str, Any]:
    """递归脱敏审计详情字典中所有含敏感关键词的键值, 返回新字典不修改入参。"""
    sanitized: dict[str, Any] = {}
    for raw_key, value in detail.items():
        key = str(raw_key)
        if _is_sensitive_key(key):
            sanitized[key] = _REDACTED_VALUE
        else:
            sanitized[key] = _sanitize_value(value)
    return sanitized


def extract_client_ip(request: Request | None) -> str:
    """从请求头 ``X-Forwarded-For`` 首段或直连客户端提取来源 IP (截断至 64 字符)。"""
    if request is None:
        return ""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first_hop = forwarded.split(",", 1)[0].strip()
        if first_hop:
            return first_hop[:_MAX_IP_LEN]
    if request.client is not None and request.client.host:
        return request.client.host[:_MAX_IP_LEN]
    return ""


def extract_user_agent(request: Request | None) -> str:
    """提取并截断请求 ``User-Agent`` 至 255 字符。"""
    if request is None:
        return ""
    return request.headers.get("user-agent", "").strip()[:_MAX_USER_AGENT_LEN]


def extract_request_id(request: Request | None) -> str:
    """优先从 ``request.state.request_id`` 提取链路追踪 ID, 退化读取 ``X-Request-ID``。"""
    if request is None:
        return ""
    state_val = getattr(request.state, "request_id", None)
    if isinstance(state_val, str) and state_val.strip():
        return state_val.strip()[:_MAX_REQUEST_ID_LEN]
    header_val = request.headers.get("x-request-id", "").strip()
    return header_val[:_MAX_REQUEST_ID_LEN]


async def record_audit_log(
    db: AsyncSession,
    *,
    actor_type: Literal["client", "admin", "system"],
    actor_id: uuid.UUID | None,
    actor_name: str,
    action: str,
    resource_type: str = "",
    resource_id: str = "",
    status: Literal["success", "denied", "failed"] = "success",
    detail: dict[str, Any] | None = None,
    request: Request | None = None,
) -> AuditLog:
    """写入单条脱敏后的不可篡改审计日志并执行 ``flush`` (不私自提交事务)。"""
    entry = AuditLog(
        actor_type=actor_type,
        actor_id=actor_id,
        actor_name=actor_name[:_MAX_ACTOR_NAME_LEN],
        action=action[:_MAX_ACTION_LEN],
        resource_type=resource_type[:_MAX_RESOURCE_LEN],
        resource_id=resource_id[:_MAX_RESOURCE_LEN],
        request_id=extract_request_id(request),
        ip_address=extract_client_ip(request),
        user_agent=extract_user_agent(request),
        status=status,
        detail_json=sanitize_audit_detail(detail) if detail is not None else {},
    )
    db.add(entry)
    await db.flush()
    return entry


__all__ = [
    "extract_client_ip",
    "extract_request_id",
    "extract_user_agent",
    "record_audit_log",
    "sanitize_audit_detail",
]
