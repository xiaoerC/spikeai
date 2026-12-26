"""CSO 双币钱包、不可变资金流水、每日签到与创作者打赏强类型 Pydantic v2 Schema。

Usage:
    from app.schemas.wallet import (
        CurrencyType,
        DailyCheckinData,
        TransferTipData,
        TransferTipRequest,
        WalletBalanceData,
        WalletTransactionData,
    )
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

CurrencyType = Literal["star", "moon"]


class WalletBalanceData(BaseModel):
    """用户双币钱包实时余额与今日签到状态。"""

    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID = Field(..., description="用户 ID")
    star_coins: int = Field(..., ge=0, description="星元余额")
    moon_gems: int = Field(..., ge=0, description="月华余额")
    version: int = Field(..., ge=0, description="钱包余额变更版本号")
    checked_in_today: bool = Field(default=False, description="今日 (UTC) 是否已签到")
    consecutive_checkin_days: int = Field(default=0, ge=0, description="当前有效连续签到天数")


class WalletTransactionData(BaseModel):
    """不可变只追加资金流水单条记录。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(..., description="流水唯一 ID")
    user_id: uuid.UUID = Field(..., description="流水归属用户 ID")
    tx_type: str = Field(..., description="业务流水类型")
    currency: CurrencyType = Field(..., description="变动币种 (star / moon)")
    amount: int = Field(..., description="变动金额 (正数入账, 负数出账)")
    balance_after: int = Field(..., ge=0, description="变动后账户余额快照")
    idempotency_key: str = Field(..., description="全局唯一幂等键")
    related_tx_id: uuid.UUID | None = Field(default=None, description="关联原流水 ID")
    counterparty_user_id: uuid.UUID | None = Field(default=None, description="对手方用户 ID")
    reference_type: str = Field(default="", description="关联业务对象类型")
    reference_id: str = Field(default="", description="关联业务对象 ID")
    description: str = Field(default="", description="可读流水说明")
    created_at: datetime = Field(..., description="流水入账时间 (UTC)")


class DailyCheckinData(BaseModel):
    """每日签到领奖响应载荷。"""

    checkin_date: date = Field(..., description="签到业务日期 (UTC)")
    reward_star_coins: int = Field(..., gt=0, description="本次发放星元奖励")
    consecutive_days: int = Field(..., ge=1, description="截至当日的连续签到天数")
    is_streak_bonus: bool = Field(default=False, description="本次是否命中连续 7 天额外奖励")
    star_coins_balance: int = Field(..., ge=0, description="签到后的星元余额")
    transaction_id: uuid.UUID = Field(..., description="对应不可变入账流水 ID")
    player_xp_gained: int = Field(default=0, ge=0, description="本次签到获得的玩家经验值")


class TransferTipRequest(BaseModel):
    """创作者/用户打赏请求体 (强制最低 10 币起赏, 杜绝低额零损刷经验)。"""

    recipient_user_id: uuid.UUID = Field(..., description="受赏用户 ID")
    currency: CurrencyType = Field(default="star", description="打赏币种 (star / moon)")
    amount: int = Field(
        ...,
        ge=10,
        le=1_000_000,
        description="打赏总额 (整数, 最低 10 币, 最高 1000000 币)",
    )
    reference_type: str = Field(
        default="creator",
        max_length=32,
        description="关联业务对象类型 (如 creator / character / mod)",
    )
    reference_id: str = Field(default="", max_length=64, description="关联业务对象 ID")
    note: str = Field(default="", max_length=200, description="打赏留言备注")

    @field_validator("reference_type", "reference_id", "note", mode="before")
    @classmethod
    def strip_text_fields(cls, value: object) -> object:
        """规范化字符串字段首尾空白。"""
        if isinstance(value, str):
            return value.strip()
        return value


class TransferTipData(BaseModel):
    """打赏转账结算结果载荷 (90% 归创作者, 10% 平台分成)。"""

    sender_tx_id: uuid.UUID = Field(..., description="付款方出账流水 ID")
    recipient_tx_id: uuid.UUID = Field(..., description="受赏方入账流水 ID")
    currency: CurrencyType = Field(..., description="打赏币种")
    gross_amount: int = Field(..., ge=10, description="打赏总金额")
    creator_net_amount: int = Field(..., ge=1, description="受赏创作者实得金额 (90%)")
    platform_fee: int = Field(..., ge=1, description="平台服务分成 (10%)")
    sender_balance_after: int = Field(..., ge=0, description="打赏后付款方剩余余额")
    recipient_user_id: uuid.UUID = Field(..., description="受赏用户 ID")
    player_xp_gained: int = Field(default=0, ge=0, description="付款方获得的玩家经验值")
    creator_xp_gained: int = Field(default=0, ge=0, description="受赏方获得的创作者经验值")


__all__ = [
    "CurrencyType",
    "DailyCheckinData",
    "TransferTipData",
    "TransferTipRequest",
    "WalletBalanceData",
    "WalletTransactionData",
]
