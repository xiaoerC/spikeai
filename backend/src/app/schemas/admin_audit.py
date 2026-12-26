"""管理后台不可篡改审计日志只读查询 Pydantic v2 模型。

Usage:
    from app.schemas.admin_audit import AuditLogOut
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AuditLogOut(BaseModel):
    """单条审计日志只读响应载荷。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="审计日志 ID")
    actor_type: Literal["client", "admin", "system"] = Field(description="操作主体类型")
    actor_id: uuid.UUID | None = Field(default=None, description="操作主体 UUID")
    actor_name: str = Field(default="", description="操作主体名称快照")
    action: str = Field(description="审计动作编码")
    resource_type: str = Field(default="", description="目标资源类型")
    resource_id: str = Field(default="", description="目标资源标识")
    request_id: str = Field(default="", description="请求链路追踪 ID")
    ip_address: str = Field(default="", description="来源 IP 地址")
    user_agent: str = Field(default="", description="客户端 User-Agent")
    status: Literal["success", "denied", "failed"] = Field(description="执行结果状态")
    detail_json: dict[str, Any] = Field(default_factory=dict, description="脱敏后的结构化详情")
    created_at: datetime = Field(description="事件记录时间 (UTC)")


__all__ = ["AuditLogOut"]
