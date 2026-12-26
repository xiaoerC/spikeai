"""初始化认证、双币资金账本、每日签到、动态 RBAC 与不可篡改审计表及双账号权限隔离。

Revision ID: 0001
Revises:
Create Date: 2026-12-26 23:00:00
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ROLE_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

_REGULAR_TABLES: tuple[str, ...] = (
    "users",
    "user_profiles",
    "user_wallets",
    "daily_checkins",
    "refresh_tokens",
    "admin_departments",
    "admin_permissions",
    "admin_roles",
    "admin_users",
    "admin_user_roles",
    "admin_role_permissions",
)
_APPEND_ONLY_TABLES: tuple[str, ...] = (
    "wallet_transactions",
    "audit_logs",
)


def _apply_runtime_role_grants() -> None:
    """当运行时最小权限数据库角色存在时, 授予常规表 DML 权限并收回账本与审计表的改删权限。"""
    app_user = os.environ.get("POSTGRES_APP_USER", "spikeai_app").strip()
    if not app_user or not _ROLE_NAME_RE.match(app_user):
        return

    regular_sql = ", ".join(f'"{t}"' for t in _REGULAR_TABLES)
    append_only_sql = ", ".join(f'"{t}"' for t in _APPEND_ONLY_TABLES)
    stmt_regular = (
        f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {regular_sql} TO "{app_user}"'
    )
    stmt_revoke = f'REVOKE ALL ON TABLE {append_only_sql} FROM "{app_user}"'
    stmt_append = f'GRANT SELECT, INSERT ON TABLE {append_only_sql} TO "{app_user}"'
    lines = [
        "DO $$",
        "BEGIN",
        f"    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = '{app_user}') THEN",  # noqa: S608
        f"        EXECUTE '{stmt_regular}';",
        f"        EXECUTE '{stmt_revoke}';",
        f"        EXECUTE '{stmt_append}';",
        "    END IF;",
        "END",
        "$$;",
    ]
    op.execute(sa.text("\n".join(lines)))


def upgrade() -> None:
    """创建全部安全身份、双币资金账本、RBAC 与审计日志表及索引约束。"""
    op.execute(sa.text('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"'))
    op.execute(sa.text("CREATE EXTENSION IF NOT EXISTS vector"))

    op.create_table(
        "users",
        sa.Column("email", sa.String(length=255), nullable=False, comment="用户唯一邮箱"),
        sa.Column(
            "hashed_password", sa.String(length=255), nullable=False, comment="Bcrypt 哈希密码"
        ),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="active",
            nullable=False,
            comment="账号状态 (active / disabled / deleted)",
        ),
        sa.Column(
            "token_version",
            sa.Integer(),
            server_default="1",
            nullable=False,
            comment="令牌版本号, 改密或封禁时递增以全端吊销旧 JWT",
        ),
        sa.Column("invite_code", sa.String(length=32), nullable=False, comment="专属邀请码"),
        sa.Column("invited_by_id", sa.Uuid(), nullable=True, comment="邀请人用户 ID"),
        sa.Column("id", sa.Uuid(), nullable=False, comment="主键 UUID"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="创建时间 (UTC)",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="更新时间 (UTC)",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'disabled', 'deleted')",
            name=op.f("ck_users_users_status_valid"),
        ),
        sa.CheckConstraint(
            "token_version >= 1",
            name=op.f("ck_users_users_token_version_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_id"],
            ["users.id"],
            name=op.f("fk_users_invited_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)
    op.create_index(op.f("ix_users_invite_code"), "users", ["invite_code"], unique=True)
    op.create_index(op.f("ix_users_invited_by_id"), "users", ["invited_by_id"], unique=False)
    op.create_index(op.f("ix_users_status"), "users", ["status"], unique=False)

    op.create_table(
        "user_profiles",
        sa.Column("user_id", sa.Uuid(), nullable=False, comment="关联用户 ID"),
        sa.Column("username", sa.String(length=64), nullable=False, comment="用户展示昵称"),
        sa.Column(
            "is_custom_username",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
            comment="是否已自定义昵称",
        ),
        sa.Column(
            "avatar_url",
            sa.Text(),
            server_default="",
            nullable=False,
            comment="头像受控代理路径或 URL",
        ),
        sa.Column(
            "bio", sa.String(length=500), server_default="", nullable=False, comment="个人简介"
        ),
        sa.Column(
            "vip_level", sa.Integer(), server_default="0", nullable=False, comment="会员等级"
        ),
        sa.Column(
            "player_level", sa.Integer(), server_default="1", nullable=False, comment="玩家等级"
        ),
        sa.Column(
            "player_xp", sa.BigInteger(), server_default="0", nullable=False, comment="玩家经验值"
        ),
        sa.Column(
            "creator_level", sa.Integer(), server_default="1", nullable=False, comment="创作者等级"
        ),
        sa.Column(
            "creator_xp",
            sa.BigInteger(),
            server_default="0",
            nullable=False,
            comment="创作者经验值",
        ),
        sa.Column(
            "badges",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
            comment="已解锁勋章代码列表",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="创建时间 (UTC)",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="更新时间 (UTC)",
        ),
        sa.CheckConstraint(
            "vip_level >= 0", name=op.f("ck_user_profiles_user_profiles_vip_non_negative")
        ),
        sa.CheckConstraint(
            "player_level >= 1", name=op.f("ck_user_profiles_user_profiles_player_level_positive")
        ),
        sa.CheckConstraint(
            "player_xp >= 0", name=op.f("ck_user_profiles_user_profiles_player_xp_non_negative")
        ),
        sa.CheckConstraint(
            "creator_level >= 1", name=op.f("ck_user_profiles_user_profiles_creator_level_positive")
        ),
        sa.CheckConstraint(
            "creator_xp >= 0", name=op.f("ck_user_profiles_user_profiles_creator_xp_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_profiles_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_user_profiles")),
    )
    op.create_index(op.f("ix_user_profiles_username"), "user_profiles", ["username"], unique=False)

    op.create_table(
        "user_wallets",
        sa.Column("user_id", sa.Uuid(), nullable=False, comment="关联用户 ID"),
        sa.Column(
            "star_coins",
            sa.BigInteger(),
            server_default="0",
            nullable=False,
            comment="星元余额 (非负整数)",
        ),
        sa.Column(
            "moon_gems",
            sa.BigInteger(),
            server_default="0",
            nullable=False,
            comment="月华余额 (非负整数)",
        ),
        sa.Column(
            "version",
            sa.Integer(),
            server_default="0",
            nullable=False,
            comment="单调递增余额变更版本号",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="创建时间 (UTC)",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="更新时间 (UTC)",
        ),
        sa.CheckConstraint(
            "star_coins >= 0", name=op.f("ck_user_wallets_user_wallets_star_non_negative")
        ),
        sa.CheckConstraint(
            "moon_gems >= 0", name=op.f("ck_user_wallets_user_wallets_moon_non_negative")
        ),
        sa.CheckConstraint(
            "version >= 0", name=op.f("ck_user_wallets_user_wallets_version_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_wallets_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_user_wallets")),
    )

    op.create_table(
        "wallet_transactions",
        sa.Column("user_id", sa.Uuid(), nullable=False, comment="流水归属用户 ID"),
        sa.Column("tx_type", sa.String(length=32), nullable=False, comment="流水类型"),
        sa.Column("currency", sa.String(length=16), nullable=False, comment="币种 (star / moon)"),
        sa.Column("amount", sa.BigInteger(), nullable=False, comment="变动金额"),
        sa.Column("balance_after", sa.BigInteger(), nullable=False, comment="本次变动后的余额快照"),
        sa.Column(
            "idempotency_key", sa.String(length=128), nullable=False, comment="全站唯一幂等键"
        ),
        sa.Column("related_tx_id", sa.Uuid(), nullable=True, comment="关联原流水 ID"),
        sa.Column("counterparty_user_id", sa.Uuid(), nullable=True, comment="对手方用户 ID"),
        sa.Column(
            "reference_type",
            sa.String(length=32),
            server_default="",
            nullable=False,
            comment="业务关联对象类型",
        ),
        sa.Column(
            "reference_id",
            sa.String(length=64),
            server_default="",
            nullable=False,
            comment="业务关联对象 ID",
        ),
        sa.Column(
            "description", sa.Text(), server_default="", nullable=False, comment="流水可读说明"
        ),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
            comment="结构化扩展元数据",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="流水入账时间 (UTC)",
        ),
        sa.Column("id", sa.Uuid(), nullable=False, comment="主键 UUID"),
        sa.CheckConstraint(
            "currency IN ('star', 'moon')",
            name=op.f("ck_wallet_transactions_wallet_tx_currency_valid"),
        ),
        sa.CheckConstraint(
            "amount != 0", name=op.f("ck_wallet_transactions_wallet_tx_amount_non_zero")
        ),
        sa.CheckConstraint(
            "balance_after >= 0", name=op.f("ck_wallet_transactions_wallet_tx_balance_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["counterparty_user_id"],
            ["users.id"],
            name=op.f("fk_wallet_transactions_counterparty_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["related_tx_id"],
            ["wallet_transactions.id"],
            name=op.f("fk_wallet_transactions_related_tx_id_wallet_transactions"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_wallet_transactions_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_wallet_transactions")),
        sa.UniqueConstraint("idempotency_key", name=op.f("uq_wallet_transactions_idempotency_key")),
    )
    op.create_index(
        op.f("ix_wallet_transactions_related_tx_id"),
        "wallet_transactions",
        ["related_tx_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_wallet_transactions_tx_type"), "wallet_transactions", ["tx_type"], unique=False
    )
    op.create_index(
        op.f("ix_wallet_transactions_user_id"), "wallet_transactions", ["user_id"], unique=False
    )
    op.create_index(
        "ix_wallet_tx_type_created", "wallet_transactions", ["tx_type", "created_at"], unique=False
    )
    op.create_index(
        "ix_wallet_tx_user_created", "wallet_transactions", ["user_id", "created_at"], unique=False
    )
    op.create_index(
        "uq_wallet_tx_refund_once",
        "wallet_transactions",
        ["related_tx_id"],
        unique=True,
        postgresql_where=sa.text("tx_type = 'admin_refund' AND related_tx_id IS NOT NULL"),
    )

    op.create_table(
        "daily_checkins",
        sa.Column("user_id", sa.Uuid(), nullable=False, comment="签到用户 ID"),
        sa.Column("checkin_date", sa.Date(), nullable=False, comment="签到业务日期 (UTC)"),
        sa.Column("reward_star_coins", sa.Integer(), nullable=False, comment="本次签到发放星元数"),
        sa.Column(
            "consecutive_days",
            sa.Integer(),
            server_default="1",
            nullable=False,
            comment="连续签到天数",
        ),
        sa.Column("transaction_id", sa.Uuid(), nullable=False, comment="对应资金入账流水 ID"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="签到时间 (UTC)",
        ),
        sa.Column("id", sa.Uuid(), nullable=False, comment="主键 UUID"),
        sa.CheckConstraint(
            "reward_star_coins > 0", name=op.f("ck_daily_checkins_daily_checkins_reward_positive")
        ),
        sa.CheckConstraint(
            "consecutive_days >= 1", name=op.f("ck_daily_checkins_daily_checkins_streak_positive")
        ),
        sa.ForeignKeyConstraint(
            ["transaction_id"],
            ["wallet_transactions.id"],
            name=op.f("fk_daily_checkins_transaction_id_wallet_transactions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_daily_checkins_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_daily_checkins")),
        sa.UniqueConstraint("transaction_id", name=op.f("uq_daily_checkins_transaction_id")),
        sa.UniqueConstraint("user_id", "checkin_date", name="uq_daily_checkins_user_date"),
    )
    op.create_index(op.f("ix_daily_checkins_user_id"), "daily_checkins", ["user_id"], unique=False)

    op.create_table(
        "refresh_tokens",
        sa.Column("subject_id", sa.Uuid(), nullable=False, comment="主体 ID"),
        sa.Column("audience", sa.String(length=32), nullable=False, comment="令牌受众"),
        sa.Column("family_id", sa.Uuid(), nullable=False, comment="令牌轮换家族 ID"),
        sa.Column(
            "token_hash", sa.String(length=64), nullable=False, comment="Refresh Token SHA-256 摘要"
        ),
        sa.Column(
            "expires_at", sa.DateTime(timezone=True), nullable=False, comment="过期时间 (UTC)"
        ),
        sa.Column(
            "revoked_at", sa.DateTime(timezone=True), nullable=True, comment="吊销时间 (UTC)"
        ),
        sa.Column("replaced_by_id", sa.Uuid(), nullable=True, comment="轮换后的新令牌 ID"),
        sa.Column(
            "ip_address",
            sa.String(length=64),
            server_default="",
            nullable=False,
            comment="签发时客户端 IP",
        ),
        sa.Column(
            "user_agent",
            sa.String(length=255),
            server_default="",
            nullable=False,
            comment="签发时 User-Agent",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="签发时间 (UTC)",
        ),
        sa.Column("id", sa.Uuid(), nullable=False, comment="主键 UUID"),
        sa.CheckConstraint(
            "audience IN ('spikeai:client', 'spikeai:admin')",
            name=op.f("ck_refresh_tokens_refresh_tokens_audience_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["replaced_by_id"],
            ["refresh_tokens.id"],
            name=op.f("fk_refresh_tokens_replaced_by_id_refresh_tokens"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_tokens_token_hash")),
    )
    op.create_index(
        op.f("ix_refresh_tokens_expires_at"), "refresh_tokens", ["expires_at"], unique=False
    )
    op.create_index("ix_refresh_tokens_family", "refresh_tokens", ["family_id"], unique=False)
    op.create_index(
        "ix_refresh_tokens_subject_aud", "refresh_tokens", ["subject_id", "audience"], unique=False
    )

    op.create_table(
        "admin_departments",
        sa.Column("name", sa.String(length=64), nullable=False, comment="部门名称"),
        sa.Column("code", sa.String(length=64), nullable=False, comment="部门唯一编码"),
        sa.Column("parent_id", sa.Uuid(), nullable=True, comment="上级部门 ID"),
        sa.Column(
            "sort_order", sa.Integer(), server_default="0", nullable=False, comment="同级排序权重"
        ),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default="active",
            nullable=False,
            comment="部门状态",
        ),
        sa.Column("id", sa.Uuid(), nullable=False, comment="主键 UUID"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="创建时间 (UTC)",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="更新时间 (UTC)",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'disabled')",
            name=op.f("ck_admin_departments_admin_dept_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["admin_departments.id"],
            name=op.f("fk_admin_departments_parent_id_admin_departments"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_departments")),
    )
    op.create_index(op.f("ix_admin_departments_code"), "admin_departments", ["code"], unique=True)
    op.create_index(
        op.f("ix_admin_departments_parent_id"), "admin_departments", ["parent_id"], unique=False
    )

    op.create_table(
        "admin_permissions",
        sa.Column("code", sa.String(length=128), nullable=False, comment="权限唯一编码"),
        sa.Column("name", sa.String(length=64), nullable=False, comment="权限展示名称"),
        sa.Column(
            "resource_type",
            sa.String(length=16),
            server_default="api",
            nullable=False,
            comment="权限类型",
        ),
        sa.Column("parent_id", sa.Uuid(), nullable=True, comment="父级权限 ID"),
        sa.Column(
            "route_path",
            sa.String(length=128),
            server_default="",
            nullable=False,
            comment="前端菜单路由路径",
        ),
        sa.Column(
            "sort_order", sa.Integer(), server_default="0", nullable=False, comment="排序权重"
        ),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default="active",
            nullable=False,
            comment="权限状态",
        ),
        sa.Column("id", sa.Uuid(), nullable=False, comment="主键 UUID"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="创建时间 (UTC)",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="更新时间 (UTC)",
        ),
        sa.CheckConstraint(
            "resource_type IN ('menu', 'button', 'api')",
            name=op.f("ck_admin_permissions_admin_perm_resource_type_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('active', 'disabled')",
            name=op.f("ck_admin_permissions_admin_perm_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["admin_permissions.id"],
            name=op.f("fk_admin_permissions_parent_id_admin_permissions"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_permissions")),
    )
    op.create_index(op.f("ix_admin_permissions_code"), "admin_permissions", ["code"], unique=True)
    op.create_index(
        op.f("ix_admin_permissions_parent_id"), "admin_permissions", ["parent_id"], unique=False
    )

    op.create_table(
        "admin_roles",
        sa.Column("code", sa.String(length=64), nullable=False, comment="角色唯一编码"),
        sa.Column("name", sa.String(length=64), nullable=False, comment="角色名称"),
        sa.Column(
            "description", sa.Text(), server_default="", nullable=False, comment="角色职责说明"
        ),
        sa.Column(
            "is_system",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
            comment="是否为系统内置不可删除角色",
        ),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default="active",
            nullable=False,
            comment="角色状态",
        ),
        sa.Column("id", sa.Uuid(), nullable=False, comment="主键 UUID"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="创建时间 (UTC)",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="更新时间 (UTC)",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'disabled')", name=op.f("ck_admin_roles_admin_role_status_valid")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_roles")),
    )
    op.create_index(op.f("ix_admin_roles_code"), "admin_roles", ["code"], unique=True)

    op.create_table(
        "admin_users",
        sa.Column("username", sa.String(length=64), nullable=False, comment="管理员登录名"),
        sa.Column("email", sa.String(length=255), nullable=False, comment="管理员邮箱"),
        sa.Column(
            "hashed_password", sa.String(length=255), nullable=False, comment="Bcrypt 哈希密码"
        ),
        sa.Column(
            "display_name", sa.String(length=64), nullable=False, comment="管理员姓名/展示名"
        ),
        sa.Column(
            "avatar_url", sa.Text(), server_default="", nullable=False, comment="管理员头像路径"
        ),
        sa.Column("department_id", sa.Uuid(), nullable=True, comment="所属部门 ID"),
        sa.Column(
            "is_super_admin",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
            comment="是否超级管理员",
        ),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default="active",
            nullable=False,
            comment="账号状态",
        ),
        sa.Column(
            "token_version", sa.Integer(), server_default="1", nullable=False, comment="令牌版本号"
        ),
        sa.Column(
            "last_login_at", sa.DateTime(timezone=True), nullable=True, comment="最近登录时间 (UTC)"
        ),
        sa.Column("id", sa.Uuid(), nullable=False, comment="主键 UUID"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="创建时间 (UTC)",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="更新时间 (UTC)",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'disabled')", name=op.f("ck_admin_users_admin_user_status_valid")
        ),
        sa.CheckConstraint(
            "token_version >= 1", name=op.f("ck_admin_users_admin_user_token_version_positive")
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["admin_departments.id"],
            name=op.f("fk_admin_users_department_id_admin_departments"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_users")),
    )
    op.create_index(
        op.f("ix_admin_users_department_id"), "admin_users", ["department_id"], unique=False
    )
    op.create_index(op.f("ix_admin_users_email"), "admin_users", ["email"], unique=True)
    op.create_index(op.f("ix_admin_users_status"), "admin_users", ["status"], unique=False)
    op.create_index(op.f("ix_admin_users_username"), "admin_users", ["username"], unique=True)

    op.create_table(
        "admin_user_roles",
        sa.Column("admin_user_id", sa.Uuid(), nullable=False),
        sa.Column("admin_role_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["admin_role_id"],
            ["admin_roles.id"],
            name=op.f("fk_admin_user_roles_admin_role_id_admin_roles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["admin_user_id"],
            ["admin_users.id"],
            name=op.f("fk_admin_user_roles_admin_user_id_admin_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("admin_user_id", "admin_role_id", name=op.f("pk_admin_user_roles")),
    )

    op.create_table(
        "admin_role_permissions",
        sa.Column("admin_role_id", sa.Uuid(), nullable=False),
        sa.Column("admin_permission_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["admin_permission_id"],
            ["admin_permissions.id"],
            name=op.f("fk_admin_role_permissions_admin_permission_id_admin_permissions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["admin_role_id"],
            ["admin_roles.id"],
            name=op.f("fk_admin_role_permissions_admin_role_id_admin_roles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "admin_role_id", "admin_permission_id", name=op.f("pk_admin_role_permissions")
        ),
    )

    op.create_table(
        "audit_logs",
        sa.Column("actor_type", sa.String(length=16), nullable=False, comment="操作主体类型"),
        sa.Column("actor_id", sa.Uuid(), nullable=True, comment="操作主体 UUID"),
        sa.Column(
            "actor_name",
            sa.String(length=128),
            server_default="",
            nullable=False,
            comment="操作主体名称快照",
        ),
        sa.Column("action", sa.String(length=128), nullable=False, comment="审计动作编码"),
        sa.Column(
            "resource_type",
            sa.String(length=64),
            server_default="",
            nullable=False,
            comment="目标资源类型",
        ),
        sa.Column(
            "resource_id",
            sa.String(length=64),
            server_default="",
            nullable=False,
            comment="目标资源标识",
        ),
        sa.Column(
            "request_id",
            sa.String(length=64),
            server_default="",
            nullable=False,
            comment="请求追踪 ID",
        ),
        sa.Column(
            "ip_address",
            sa.String(length=64),
            server_default="",
            nullable=False,
            comment="来源 IP 地址",
        ),
        sa.Column(
            "user_agent",
            sa.String(length=255),
            server_default="",
            nullable=False,
            comment="客户端 User-Agent",
        ),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default="success",
            nullable=False,
            comment="执行结果状态",
        ),
        sa.Column(
            "detail_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
            comment="脱敏后的结构化审计详情",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
            comment="事件记录时间 (UTC)",
        ),
        sa.Column("id", sa.Uuid(), nullable=False, comment="主键 UUID"),
        sa.CheckConstraint(
            "actor_type IN ('client', 'admin', 'system')",
            name=op.f("ck_audit_logs_audit_logs_actor_type_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('success', 'denied', 'failed')",
            name=op.f("ck_audit_logs_audit_logs_status_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index(
        "ix_audit_logs_action_created", "audit_logs", ["action", "created_at"], unique=False
    )
    op.create_index(
        "ix_audit_logs_actor_created",
        "audit_logs",
        ["actor_type", "actor_id", "created_at"],
        unique=False,
    )
    op.create_index(op.f("ix_audit_logs_actor_id"), "audit_logs", ["actor_id"], unique=False)
    op.create_index(op.f("ix_audit_logs_created_at"), "audit_logs", ["created_at"], unique=False)
    op.create_index(op.f("ix_audit_logs_request_id"), "audit_logs", ["request_id"], unique=False)
    op.create_index(
        "ix_audit_logs_resource", "audit_logs", ["resource_type", "resource_id"], unique=False
    )

    _apply_runtime_role_grants()


def downgrade() -> None:
    """按外键依赖逆序回滚全部核心表。"""
    op.drop_table("audit_logs")
    op.drop_table("admin_role_permissions")
    op.drop_table("admin_user_roles")
    op.drop_table("admin_users")
    op.drop_table("admin_roles")
    op.drop_table("admin_permissions")
    op.drop_table("admin_departments")
    op.drop_table("refresh_tokens")
    op.drop_table("daily_checkins")
    op.drop_table("wallet_transactions")
    op.drop_table("user_wallets")
    op.drop_table("user_profiles")
    op.drop_table("users")
