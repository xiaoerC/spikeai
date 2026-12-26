"""C 端用户、资料、钱包、不可变流水账本、每日签到与 Refresh Token 家族模型。

Usage:
    from app.models.user import User, UserProfile, UserWallet, WalletTransaction
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """C 端用户认证主表。"""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'disabled', 'deleted')",
            name="users_status_valid",
        ),
        CheckConstraint("token_version >= 1", name="users_token_version_positive"),
    )

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
        comment="用户唯一邮箱",
    )
    hashed_password: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Bcrypt 哈希密码",
    )
    status: Mapped[str] = mapped_column(
        String(32),
        default="active",
        server_default="active",
        nullable=False,
        index=True,
        comment="账号状态 (active / disabled / deleted)",
    )
    token_version: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default="1",
        nullable=False,
        comment="令牌版本号, 改密或封禁时递增以全端吊销旧 JWT",
    )
    invite_code: Mapped[str] = mapped_column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="专属邀请码",
    )
    invited_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="邀请人用户 ID",
    )

    profile: Mapped[UserProfile] = relationship(
        "UserProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    wallet: Mapped[UserWallet] = relationship(
        "UserWallet",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )


class UserProfile(TimestampMixin, Base):
    """C 端用户资料与成长等级表。"""

    __tablename__ = "user_profiles"
    __table_args__ = (
        CheckConstraint("vip_level >= 0", name="user_profiles_vip_non_negative"),
        CheckConstraint("player_level >= 1", name="user_profiles_player_level_positive"),
        CheckConstraint("player_xp >= 0", name="user_profiles_player_xp_non_negative"),
        CheckConstraint("creator_level >= 1", name="user_profiles_creator_level_positive"),
        CheckConstraint("creator_xp >= 0", name="user_profiles_creator_xp_non_negative"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        comment="关联用户 ID",
    )
    username: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="用户展示昵称",
    )
    is_custom_username: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False,
        comment="是否已自定义昵称",
    )
    avatar_url: Mapped[str] = mapped_column(
        Text,
        default="",
        server_default="",
        nullable=False,
        comment="头像受控代理路径或 URL",
    )
    bio: Mapped[str] = mapped_column(
        String(500),
        default="",
        server_default="",
        nullable=False,
        comment="个人简介",
    )
    vip_level: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
        comment="会员等级",
    )
    player_level: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default="1",
        nullable=False,
        comment="玩家等级",
    )
    player_xp: Mapped[int] = mapped_column(
        BigInteger,
        default=0,
        server_default="0",
        nullable=False,
        comment="玩家经验值",
    )
    creator_level: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default="1",
        nullable=False,
        comment="创作者等级",
    )
    creator_xp: Mapped[int] = mapped_column(
        BigInteger,
        default=0,
        server_default="0",
        nullable=False,
        comment="创作者经验值",
    )
    badges: Mapped[list[str]] = mapped_column(
        JSONB,
        default=list,
        server_default=text("'[]'::jsonb"),
        nullable=False,
        comment="已解锁勋章代码列表",
    )

    user: Mapped[User] = relationship("User", back_populates="profile")


class UserWallet(TimestampMixin, Base):
    """CSO 双币钱包表 (强制非负余额约束 + 行级悲观锁更新)。"""

    __tablename__ = "user_wallets"
    __table_args__ = (
        CheckConstraint("star_coins >= 0", name="user_wallets_star_non_negative"),
        CheckConstraint("moon_gems >= 0", name="user_wallets_moon_non_negative"),
        CheckConstraint("version >= 0", name="user_wallets_version_non_negative"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        comment="关联用户 ID",
    )
    star_coins: Mapped[int] = mapped_column(
        BigInteger,
        default=0,
        server_default="0",
        nullable=False,
        comment="星元余额 (非负整数)",
    )
    moon_gems: Mapped[int] = mapped_column(
        BigInteger,
        default=0,
        server_default="0",
        nullable=False,
        comment="月华余额 (非负整数)",
    )
    version: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
        comment="单调递增余额变更版本号",
    )

    user: Mapped[User] = relationship("User", back_populates="wallet")


class WalletTransaction(UUIDPrimaryKeyMixin, Base):
    """不可变只追加资金流水账本 (运行时账号仅具 SELECT/INSERT 权限)。"""

    __tablename__ = "wallet_transactions"
    __table_args__ = (
        CheckConstraint("currency IN ('star', 'moon')", name="wallet_tx_currency_valid"),
        CheckConstraint("amount != 0", name="wallet_tx_amount_non_zero"),
        CheckConstraint("balance_after >= 0", name="wallet_tx_balance_non_negative"),
        Index("ix_wallet_tx_user_created", "user_id", "created_at"),
        Index("ix_wallet_tx_type_created", "tx_type", "created_at"),
        Index(
            "uq_wallet_tx_refund_once",
            "related_tx_id",
            unique=True,
            postgresql_where=text("tx_type = 'admin_refund' AND related_tx_id IS NOT NULL"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="流水归属用户 ID",
    )
    tx_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        index=True,
        comment="流水类型 (register_bonus/daily_checkin/chat_freeze/chat_refund/tip_send 等)",
    )
    currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        comment="币种 (star / moon)",
    )
    amount: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        comment="变动金额 (正数入账, 负数出账, 严禁为 0)",
    )
    balance_after: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        comment="本次变动后的余额快照",
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(128),
        unique=True,
        nullable=False,
        comment="全站唯一幂等键, 防止并发重放扣费或入账",
    )
    related_tx_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("wallet_transactions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="关联原流水 ID (用于冻结结算、退款与冲正溯源)",
    )
    counterparty_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        comment="对手方用户 ID (打赏/邀请等场景)",
    )
    reference_type: Mapped[str] = mapped_column(
        String(32),
        default="",
        server_default="",
        nullable=False,
        comment="业务关联对象类型 (chat_run / character / mod / admin_op)",
    )
    reference_id: Mapped[str] = mapped_column(
        String(64),
        default="",
        server_default="",
        nullable=False,
        comment="业务关联对象 ID",
    )
    description: Mapped[str] = mapped_column(
        Text,
        default="",
        server_default="",
        nullable=False,
        comment="流水可读说明",
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=dict,
        server_default=text("'{}'::jsonb"),
        nullable=False,
        comment="结构化扩展元数据",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
        comment="流水入账时间 (UTC)",
    )


class DailyCheckin(UUIDPrimaryKeyMixin, Base):
    """每日签到记录表 (联合唯一约束杜绝并发双击重复领奖)。"""

    __tablename__ = "daily_checkins"
    __table_args__ = (
        UniqueConstraint("user_id", "checkin_date", name="uq_daily_checkins_user_date"),
        CheckConstraint("reward_star_coins > 0", name="daily_checkins_reward_positive"),
        CheckConstraint("consecutive_days >= 1", name="daily_checkins_streak_positive"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="签到用户 ID",
    )
    checkin_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        comment="签到业务日期 (UTC)",
    )
    reward_star_coins: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="本次签到发放星元数",
    )
    consecutive_days: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default="1",
        nullable=False,
        comment="截至当日的连续签到天数",
    )
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("wallet_transactions.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
        comment="对应资金入账流水 ID",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
        comment="签到时间 (UTC)",
    )


class RefreshToken(UUIDPrimaryKeyMixin, Base):
    """双端 Refresh Token 家族表 (支持安全轮换与重放全族吊销)。"""

    __tablename__ = "refresh_tokens"
    __table_args__ = (
        CheckConstraint(
            "audience IN ('spikeai:client', 'spikeai:admin')",
            name="refresh_tokens_audience_valid",
        ),
        Index("ix_refresh_tokens_subject_aud", "subject_id", "audience"),
        Index("ix_refresh_tokens_family", "family_id"),
    )

    subject_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        comment="主体 ID (C 端 users.id 或后台 admin_users.id)",
    )
    audience: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        comment="令牌受众 (spikeai:client / spikeai:admin)",
    )
    family_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        comment="令牌轮换家族 ID, 重放时按家族一键吊销",
    )
    token_hash: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
        comment="Refresh Token 原文 SHA-256 摘要 (不存明文)",
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        comment="过期时间 (UTC)",
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="吊销时间 (UTC, 非空表示已失效)",
    )
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("refresh_tokens.id", ondelete="SET NULL"),
        nullable=True,
        comment="轮换后的新令牌 ID",
    )
    ip_address: Mapped[str] = mapped_column(
        String(64),
        default="",
        server_default="",
        nullable=False,
        comment="签发时客户端 IP",
    )
    user_agent: Mapped[str] = mapped_column(
        String(255),
        default="",
        server_default="",
        nullable=False,
        comment="签发时客户端 User-Agent",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
        comment="签发时间 (UTC)",
    )


__all__ = [
    "DailyCheckin",
    "RefreshToken",
    "User",
    "UserProfile",
    "UserWallet",
    "WalletTransaction",
]
