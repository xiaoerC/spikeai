"""管理后台财务治理、流水检索、人工调账与幂等退款冲正 Pydantic v2 模型。

Usage:
    from app.schemas.admin_finance import (
        AdminFinanceAdjustRequest,
        AdminFinanceMutationOut,
        AdminFinanceRefundRequest,
        AdminWalletTransactionOut,
    )
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_MAX_SINGLE_ADJUST_AMOUNT = 10_000_000_000


class AdminWalletTransactionOut(BaseModel):
    """后台资金流水账本条目输出。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="流水 ID")
    user_id: uuid.UUID = Field(description="用户 ID")
    user_email: str | None = Field(default=None, description="用户邮箱")
    username: str | None = Field(default=None, description="用户展示昵称")
    tx_type: str = Field(description="流水类型")
    currency: Literal["star", "moon"] = Field(description="币种 (star / moon)")
    amount: int = Field(description="变动金额 (正数入账, 负数出账)")
    balance_after: int = Field(ge=0, description="变动后余额快照")
    idempotency_key: str = Field(description="全站唯一幂等键")
    related_tx_id: uuid.UUID | None = Field(default=None, description="关联原流水 ID")
    counterparty_user_id: uuid.UUID | None = Field(default=None, description="对手方用户 ID")
    reference_type: str = Field(default="", description="业务关联对象类型")
    reference_id: str = Field(default="", description="业务关联对象 ID")
    description: str = Field(default="", description="流水可读说明")
    metadata_json: dict[str, Any] = Field(default_factory=dict, description="扩展结构化元数据")
    created_at: datetime = Field(description="流水入账时间 (UTC)")


class AdminFinanceAdjustRequest(BaseModel):
    """后台人工调账请求 (需配合 Idempotency-Key 请求头)。"""

    user_id: uuid.UUID = Field(description="目标 C 端用户 ID")
    currency: Literal["star", "moon"] = Field(description="调账币种 (star / moon)")
    amount: int = Field(description="调账金额 (非零整数, 正数加款, 负数扣款)")
    reason: str = Field(min_length=2, max_length=500, description="人工调账审批事由")

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, value: int) -> int:
        """禁止零金额调账与超出安全阈值的单笔调账。"""
        if value == 0:
            msg = "调账金额不能为 0"
            raise ValueError(msg)
        if abs(value) > _MAX_SINGLE_ADJUST_AMOUNT:
            msg = "单笔调账金额超出安全上限"
            raise ValueError(msg)
        return value

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str) -> str:
        """去除事由首尾空白并确保非空。"""
        cleaned = value.strip()
        if len(cleaned) < 2:
            msg = "调账事由至少 2 个字符"
            raise ValueError(msg)
        return cleaned


class AdminFinanceRefundRequest(BaseModel):
    """后台单据反向冲正请求 (需配合 Idempotency-Key 请求头)。"""

    target_tx_id: uuid.UUID = Field(description="待反向冲正的原资金流水 ID")
    reason: str = Field(min_length=2, max_length=500, description="退款冲正事由")

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str) -> str:
        """去除冲正事由首尾空白并确保非空。"""
        cleaned = value.strip()
        if len(cleaned) < 2:
            msg = "冲正事由至少 2 个字符"
            raise ValueError(msg)
        return cleaned


class AdminFinanceMutationOut(BaseModel):
    """后台调账或冲正执行结果响应。"""

    transaction: AdminWalletTransactionOut = Field(description="生成的不可变资金流水")
    star_coins: int = Field(ge=0, description="操作后星元余额")
    moon_gems: int = Field(ge=0, description="操作后月华余额")
    wallet_version: int = Field(ge=0, description="操作后钱包版本号")
    idempotent_replay: bool = Field(
        default=False,
        description="是否命中同幂等键重放并返回既有结果",
    )


__all__ = [
    "AdminFinanceAdjustRequest",
    "AdminFinanceMutationOut",
    "AdminFinanceRefundRequest",
    "AdminWalletTransactionOut",
]
