"""Mod 广场、付费购买凭证与用户激活优先级矩阵 SQLAlchemy 2.0 ORM 模型。

通过独立的 ``user_mod_purchases`` 凭证表强校验付费 Mod 激活权限, 阻断零成本白嫖。

Usage:
    from app.models.mod import ModItem, UserActiveMod, UserModPurchase
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ModItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """叙事 Mod 模组定义表 (支持多锚点提示词补丁、受控正则与默认变量)。"""

    __tablename__ = "mod_items"
    __table_args__ = (
        CheckConstraint("price_currency IN ('star', 'moon')", name="mod_items_currency_valid"),
        CheckConstraint("price_amount >= 0", name="mod_items_price_non_negative"),
        CheckConstraint(
            "status IN ('draft', 'published', 'private', 'banned')",
            name="mod_items_status_valid",
        ),
        CheckConstraint("install_count >= 0", name="mod_items_install_non_negative"),
        Index("ix_mod_items_status_category", "status", "category"),
    )

    creator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Mod 创作者用户 ID",
    )
    name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        comment="Mod 名称",
    )
    summary: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
        default="",
        server_default="",
        comment="广场卡片一句话简介",
    )
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="Mod 详细玩法与机制说明",
    )
    category: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="gameplay",
        server_default="gameplay",
        index=True,
        comment="模组分类 (gameplay / writing / state_engine / world / ui)",
    )
    icon_url: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="Mod 图标受控代理路径",
    )
    price_currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="star",
        server_default="star",
        comment="定价币种 (star / moon)",
    )
    price_amount: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
        server_default="0",
        comment="定价金额 (0 表示免费)",
    )
    prompt_patches_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
        comment="多锚点提示词注入补丁列表",
    )
    regex_rules_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
        comment="Mod 附带的受控安全正则脚本列表",
    )
    default_variables_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
        comment="Mod 提供的默认主控变量覆写",
    )
    version: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="1.0.0",
        server_default="1.0.0",
        comment="Mod 版本号",
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="draft",
        server_default="draft",
        index=True,
        comment="Mod 发布状态 (draft / published / private / banned)",
    )
    install_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="累计装配用户数",
    )


class UserModPurchase(UUIDPrimaryKeyMixin, Base):
    """付费 Mod 购买凭证表 (防重复扣费与激活鉴权依据)。"""

    __tablename__ = "user_mod_purchases"
    __table_args__ = (
        UniqueConstraint("user_id", "mod_id", name="uq_user_mod_purchase_pair"),
        CheckConstraint("currency IN ('star', 'moon')", name="user_mod_purchase_currency_valid"),
        CheckConstraint("amount_paid >= 0", name="user_mod_purchase_amount_non_negative"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="购买用户 ID",
    )
    mod_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mod_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="已购 Mod ID",
    )
    currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        comment="支付币种 (star / moon)",
    )
    amount_paid: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        comment="实付金额快照",
    )
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("wallet_transactions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="对应资金扣费流水 ID",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
        comment="购买时间 (UTC)",
    )


class UserActiveMod(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """用户激活 Mod 优先级矩阵配置表。"""

    __tablename__ = "user_active_mods"
    __table_args__ = (
        UniqueConstraint("user_id", "mod_id", name="uq_user_active_mod_pair"),
        Index("ix_user_active_mods_user_order", "user_id", "is_active", "priority_order"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="用户 ID",
    )
    mod_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mod_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="已装配 Mod ID",
    )
    priority_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=100,
        server_default="100",
        comment="升序执行优先级权重",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
        comment="当前是否启用",
    )
    config_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
        comment="用户级 Mod 参数覆写配置",
    )


__all__ = ["ModItem", "UserActiveMod", "UserModPurchase"]
