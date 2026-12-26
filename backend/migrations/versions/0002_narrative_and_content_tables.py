"""创建角色卡、单轨世界书 (pgvector HNSW)、Mod、酒馆预设、LLM 渠道与对话 DAG 表。

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-26 23:45:00
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ROLE_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

_NEW_REGULAR_TABLES: tuple[str, ...] = (
    "characters",
    "character_metrics",
    "character_interactions",
    "character_comments",
    "character_follows",
    "world_books",
    "world_book_entries",
    "mod_items",
    "user_mod_purchases",
    "user_active_mods",
    "tavern_presets",
    "llm_providers",
    "llm_models",
    "chat_sessions",
    "story_branches",
    "chat_messages",
    "chat_control_panels",
    "chat_narrative_states",
)


def _apply_runtime_role_grants() -> None:
    """向最小权限运行时数据库账号授予新增业务表的标准 DML 权限。"""
    app_user = os.environ.get("POSTGRES_APP_USER", "spikeai_app").strip()
    if not app_user or not _ROLE_NAME_RE.match(app_user):
        return

    tables_sql = ", ".join(f'"{t}"' for t in _NEW_REGULAR_TABLES)
    stmt_grant = f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {tables_sql} TO "{app_user}"'
    lines = [
        "DO $$",
        "BEGIN",
        f"    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = '{app_user}') THEN",  # noqa: S608
        f"        EXECUTE '{stmt_grant}';",
        "    END IF;",
        "END",
        "$$;",
    ]
    op.execute(sa.text("\n".join(lines)))


def _ts_columns() -> tuple[sa.Column[object], sa.Column[object]]:
    """构造统一的 UTC created_at 与 updated_at 列定义。"""
    return (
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
    )


def _create_character_tables() -> None:
    """创建角色卡主表、指标、互动、评论与创作者关注表。"""
    c_at, u_at = _ts_columns()
    op.create_table(
        "characters",
        sa.Column("creator_id", sa.Uuid(), nullable=False, comment="创作者用户 ID"),
        sa.Column("name", sa.String(length=120), nullable=False, comment="角色名称"),
        sa.Column(
            "tagline",
            sa.String(length=280),
            server_default="",
            nullable=False,
            comment="一句话简介",
        ),
        sa.Column(
            "category",
            sa.String(length=32),
            server_default="fantasy",
            nullable=False,
            comment="角色题材分类",
        ),
        sa.Column("avatar_url", sa.Text(), server_default="", nullable=False, comment="封面路径"),
        sa.Column("banner_url", sa.Text(), server_default="", nullable=False, comment="横幅路径"),
        sa.Column("description", sa.Text(), server_default="", nullable=False, comment="角色描述"),
        sa.Column("personality", sa.Text(), server_default="", nullable=False, comment="性格摘要"),
        sa.Column("scenario", sa.Text(), server_default="", nullable=False, comment="世界观场景"),
        sa.Column(
            "first_message", sa.Text(), server_default="", nullable=False, comment="首条开场白"
        ),
        sa.Column(
            "alternate_greetings",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
            comment="备用开场白列表",
        ),
        sa.Column(
            "example_dialogues", sa.Text(), server_default="", nullable=False, comment="示例对话"
        ),
        sa.Column(
            "system_prompt", sa.Text(), server_default="", nullable=False, comment="角色系统提示词"
        ),
        sa.Column(
            "post_history_instructions",
            sa.Text(),
            server_default="",
            nullable=False,
            comment="历史后指令",
        ),
        sa.Column(
            "creator_notes", sa.Text(), server_default="", nullable=False, comment="创作者说明"
        ),
        sa.Column(
            "prologue_html", sa.Text(), server_default="", nullable=False, comment="详情页序言 HTML"
        ),
        sa.Column(
            "tags",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
            comment="角色标签数组",
        ),
        sa.Column(
            "extensions",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
            comment="SillyTavern 扩展元数据",
        ),
        sa.Column(
            "character_version",
            sa.String(length=32),
            server_default="1.0.0",
            nullable=False,
            comment="角色卡版本号",
        ),
        sa.Column(
            "spec_version",
            sa.String(length=16),
            server_default="v3",
            nullable=False,
            comment="兼容规范版本",
        ),
        sa.Column(
            "is_nsfw",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
            comment="是否成人敏感分级",
        ),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default="draft",
            nullable=False,
            comment="发布审核状态",
        ),
        sa.Column(
            "review_note",
            sa.String(length=500),
            server_default="",
            nullable=False,
            comment="运营审核备注",
        ),
        sa.Column(
            "published_at", sa.DateTime(timezone=True), nullable=True, comment="首次公开上架时间"
        ),
        sa.Column(
            "source_card_sha256",
            sa.String(length=64),
            server_default="",
            nullable=False,
            comment="导入角色卡内容 SHA-256 摘要",
        ),
        sa.Column("id", sa.Uuid(), nullable=False, comment="主键 UUID"),
        c_at,
        u_at,
        sa.CheckConstraint(
            "status IN ('draft', 'published', 'private', 'banned', 'deleted')",
            name=op.f("ck_characters_characters_status_valid"),
        ),
        sa.CheckConstraint(
            "spec_version IN ('v2', 'v3')",
            name=op.f("ck_characters_characters_spec_version_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["creator_id"],
            ["users.id"],
            name=op.f("fk_characters_creator_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_characters")),
    )
    op.create_index(op.f("ix_characters_category"), "characters", ["category"], unique=False)
    op.create_index(op.f("ix_characters_creator_id"), "characters", ["creator_id"], unique=False)
    op.create_index(op.f("ix_characters_name"), "characters", ["name"], unique=False)
    op.create_index(op.f("ix_characters_status"), "characters", ["status"], unique=False)
    op.create_index(
        "ix_characters_creator_status", "characters", ["creator_id", "status"], unique=False
    )
    op.create_index(
        "ix_characters_status_created", "characters", ["status", "created_at"], unique=False
    )

    c_at, u_at = _ts_columns()
    op.create_table(
        "character_metrics",
        sa.Column("character_id", sa.Uuid(), nullable=False, comment="关联角色卡 ID"),
        sa.Column("view_count", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("chat_count", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("message_count", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("like_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("favorite_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("comment_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("rating_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("rating_sum", sa.Integer(), server_default="0", nullable=False),
        sa.Column("tip_total_coins", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("hot_score", sa.Float(), server_default="0", nullable=False),
        c_at,
        u_at,
        sa.CheckConstraint(
            "view_count >= 0", name=op.f("ck_character_metrics_char_metrics_views_non_negative")
        ),
        sa.CheckConstraint(
            "chat_count >= 0", name=op.f("ck_character_metrics_char_metrics_chats_non_negative")
        ),
        sa.CheckConstraint(
            "message_count >= 0", name=op.f("ck_character_metrics_char_metrics_msgs_non_negative")
        ),
        sa.CheckConstraint(
            "like_count >= 0", name=op.f("ck_character_metrics_char_metrics_likes_non_negative")
        ),
        sa.CheckConstraint(
            "favorite_count >= 0", name=op.f("ck_character_metrics_char_metrics_favs_non_negative")
        ),
        sa.CheckConstraint(
            "comment_count >= 0",
            name=op.f("ck_character_metrics_char_metrics_comments_non_negative"),
        ),
        sa.CheckConstraint(
            "rating_count >= 0",
            name=op.f("ck_character_metrics_char_metrics_rating_cnt_non_negative"),
        ),
        sa.CheckConstraint(
            "rating_sum >= 0",
            name=op.f("ck_character_metrics_char_metrics_rating_sum_non_negative"),
        ),
        sa.CheckConstraint(
            "tip_total_coins >= 0", name=op.f("ck_character_metrics_char_metrics_tips_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["character_id"],
            ["characters.id"],
            name=op.f("fk_character_metrics_character_id_characters"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("character_id", name=op.f("pk_character_metrics")),
    )
    op.create_index(
        op.f("ix_character_metrics_hot_score"), "character_metrics", ["hot_score"], unique=False
    )

    c_at, u_at = _ts_columns()
    op.create_table(
        "character_interactions",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("character_id", sa.Uuid(), nullable=False),
        sa.Column("is_liked", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_favorited", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        c_at,
        u_at,
        sa.CheckConstraint(
            "rating IS NULL OR (rating >= 1 AND rating <= 5)",
            name=op.f("ck_character_interactions_char_interactions_rating_range"),
        ),
        sa.ForeignKeyConstraint(
            ["character_id"],
            ["characters.id"],
            name=op.f("fk_character_interactions_character_id_characters"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_character_interactions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_character_interactions")),
        sa.UniqueConstraint("user_id", "character_id", name="uq_char_interactions_user_char"),
    )
    op.create_index(
        op.f("ix_character_interactions_character_id"),
        "character_interactions",
        ["character_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_character_interactions_user_id"),
        "character_interactions",
        ["user_id"],
        unique=False,
    )

    c_at, u_at = _ts_columns()
    op.create_table(
        "character_comments",
        sa.Column("character_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        c_at,
        u_at,
        sa.ForeignKeyConstraint(
            ["character_id"],
            ["characters.id"],
            name=op.f("fk_character_comments_character_id_characters"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["character_comments.id"],
            name=op.f("fk_character_comments_parent_id_character_comments"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_character_comments_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_character_comments")),
    )
    op.create_index(
        op.f("ix_character_comments_character_id"),
        "character_comments",
        ["character_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_character_comments_parent_id"), "character_comments", ["parent_id"], unique=False
    )
    op.create_index(
        op.f("ix_character_comments_user_id"), "character_comments", ["user_id"], unique=False
    )
    op.create_index(
        "ix_char_comments_char_created",
        "character_comments",
        ["character_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "character_follows",
        sa.Column("follower_id", sa.Uuid(), nullable=False),
        sa.Column("creator_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "follower_id != creator_id",
            name=op.f("ck_character_follows_char_follows_no_self_follow"),
        ),
        sa.ForeignKeyConstraint(
            ["creator_id"],
            ["users.id"],
            name=op.f("fk_character_follows_creator_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["follower_id"],
            ["users.id"],
            name=op.f("fk_character_follows_follower_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_character_follows")),
        sa.UniqueConstraint("follower_id", "creator_id", name="uq_char_follows_pair"),
    )
    op.create_index(
        op.f("ix_character_follows_creator_id"), "character_follows", ["creator_id"], unique=False
    )
    op.create_index(
        op.f("ix_character_follows_follower_id"), "character_follows", ["follower_id"], unique=False
    )


def _create_worldbook_and_mod_tables() -> None:
    """创建单轨世界书 (含 pgvector HNSW 索引) 与 Mod 矩阵表。"""
    c_at, u_at = _ts_columns()
    op.create_table(
        "world_books",
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("character_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("is_public", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("scan_depth", sa.Integer(), server_default="6", nullable=False),
        sa.Column("token_budget", sa.Integer(), server_default="2048", nullable=False),
        sa.Column("recursive_scan", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("max_recursion_depth", sa.Integer(), server_default="2", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        c_at,
        u_at,
        sa.CheckConstraint(
            "scan_depth >= 1 AND scan_depth <= 50", name=op.f("ck_world_books_wb_scan_depth_range")
        ),
        sa.CheckConstraint(
            "token_budget >= 128 AND token_budget <= 32768",
            name=op.f("ck_world_books_wb_token_budget_range"),
        ),
        sa.CheckConstraint(
            "max_recursion_depth >= 0 AND max_recursion_depth <= 3",
            name=op.f("ck_world_books_wb_recursion_depth_range"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_world_books_wb_version_positive")),
        sa.ForeignKeyConstraint(
            ["character_id"],
            ["characters.id"],
            name=op.f("fk_world_books_character_id_characters"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            name=op.f("fk_world_books_owner_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_world_books")),
    )
    op.create_index(
        op.f("ix_world_books_character_id"), "world_books", ["character_id"], unique=False
    )
    op.create_index(op.f("ix_world_books_is_public"), "world_books", ["is_public"], unique=False)
    op.create_index(
        op.f("ix_world_books_owner_user_id"), "world_books", ["owner_user_id"], unique=False
    )
    op.create_index(
        "ix_world_books_owner_public", "world_books", ["owner_user_id", "is_public"], unique=False
    )

    c_at, u_at = _ts_columns()
    op.create_table(
        "world_book_entries",
        sa.Column("world_book_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=160), server_default="", nullable=False),
        sa.Column(
            "keys",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "secondary_keys",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("selective", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "selective_logic", sa.String(length=16), server_default="and_any", nullable=False
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_digest", sa.String(length=64), server_default="", nullable=False),
        sa.Column("constant", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("insertion_order", sa.Integer(), server_default="100", nullable=False),
        sa.Column("position", sa.String(length=32), server_default="before_char", nullable=False),
        sa.Column("depth", sa.Integer(), server_default="4", nullable=False),
        sa.Column("token_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("embedding", Vector(1536), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        c_at,
        u_at,
        sa.CheckConstraint(
            "selective_logic IN ('and_any', 'and_all', 'not_any', 'not_all')",
            name=op.f("ck_world_book_entries_wb_entries_selective_logic_valid"),
        ),
        sa.CheckConstraint(
            "position IN ('before_char', 'after_char', 'before_an', 'after_an', 'at_depth')",
            name=op.f("ck_world_book_entries_wb_entries_position_valid"),
        ),
        sa.CheckConstraint(
            "depth >= 0 AND depth <= 50", name=op.f("ck_world_book_entries_wb_entries_depth_range")
        ),
        sa.CheckConstraint(
            "token_count >= 0",
            name=op.f("ck_world_book_entries_wb_entries_token_count_non_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["world_book_id"],
            ["world_books.id"],
            name=op.f("fk_world_book_entries_world_book_id_world_books"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_world_book_entries")),
    )
    op.create_index(
        op.f("ix_world_book_entries_world_book_id"),
        "world_book_entries",
        ["world_book_id"],
        unique=False,
    )
    op.create_index(
        "ix_wb_entries_book_enabled_order",
        "world_book_entries",
        ["world_book_id", "enabled", "insertion_order"],
        unique=False,
    )
    op.execute(
        sa.text(
            "CREATE INDEX ix_world_book_entries_embedding_hnsw "
            "ON world_book_entries USING hnsw (embedding vector_cosine_ops) "
            "WITH (m = 16, ef_construction = 64) "
            "WHERE embedding IS NOT NULL"
        )
    )

    c_at, u_at = _ts_columns()
    op.create_table(
        "mod_items",
        sa.Column("creator_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("summary", sa.String(length=300), server_default="", nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("category", sa.String(length=32), server_default="gameplay", nullable=False),
        sa.Column("icon_url", sa.Text(), server_default="", nullable=False),
        sa.Column("price_currency", sa.String(length=16), server_default="star", nullable=False),
        sa.Column("price_amount", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column(
            "prompt_patches_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "regex_rules_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "default_variables_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("version", sa.String(length=32), server_default="1.0.0", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="draft", nullable=False),
        sa.Column("install_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        c_at,
        u_at,
        sa.CheckConstraint(
            "price_currency IN ('star', 'moon')", name=op.f("ck_mod_items_mod_items_currency_valid")
        ),
        sa.CheckConstraint(
            "price_amount >= 0", name=op.f("ck_mod_items_mod_items_price_non_negative")
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'published', 'private', 'banned')",
            name=op.f("ck_mod_items_mod_items_status_valid"),
        ),
        sa.CheckConstraint(
            "install_count >= 0", name=op.f("ck_mod_items_mod_items_install_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["creator_id"],
            ["users.id"],
            name=op.f("fk_mod_items_creator_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mod_items")),
    )
    op.create_index(op.f("ix_mod_items_category"), "mod_items", ["category"], unique=False)
    op.create_index(op.f("ix_mod_items_creator_id"), "mod_items", ["creator_id"], unique=False)
    op.create_index(op.f("ix_mod_items_status"), "mod_items", ["status"], unique=False)
    op.create_index(
        "ix_mod_items_status_category", "mod_items", ["status", "category"], unique=False
    )

    op.create_table(
        "user_mod_purchases",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("mod_id", sa.Uuid(), nullable=False),
        sa.Column("currency", sa.String(length=16), nullable=False),
        sa.Column("amount_paid", sa.BigInteger(), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "currency IN ('star', 'moon')",
            name=op.f("ck_user_mod_purchases_user_mod_purchase_currency_valid"),
        ),
        sa.CheckConstraint(
            "amount_paid >= 0",
            name=op.f("ck_user_mod_purchases_user_mod_purchase_amount_non_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["mod_id"],
            ["mod_items.id"],
            name=op.f("fk_user_mod_purchases_mod_id_mod_items"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["transaction_id"],
            ["wallet_transactions.id"],
            name=op.f("fk_user_mod_purchases_transaction_id_wallet_transactions"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_mod_purchases_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_mod_purchases")),
        sa.UniqueConstraint("user_id", "mod_id", name="uq_user_mod_purchase_pair"),
    )
    op.create_index(
        op.f("ix_user_mod_purchases_mod_id"), "user_mod_purchases", ["mod_id"], unique=False
    )
    op.create_index(
        op.f("ix_user_mod_purchases_transaction_id"),
        "user_mod_purchases",
        ["transaction_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_user_mod_purchases_user_id"), "user_mod_purchases", ["user_id"], unique=False
    )

    c_at, u_at = _ts_columns()
    op.create_table(
        "user_active_mods",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("mod_id", sa.Uuid(), nullable=False),
        sa.Column("priority_order", sa.Integer(), server_default="100", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "config_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        c_at,
        u_at,
        sa.ForeignKeyConstraint(
            ["mod_id"],
            ["mod_items.id"],
            name=op.f("fk_user_active_mods_mod_id_mod_items"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_active_mods_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_active_mods")),
        sa.UniqueConstraint("user_id", "mod_id", name="uq_user_active_mod_pair"),
    )
    op.create_index(
        op.f("ix_user_active_mods_mod_id"), "user_active_mods", ["mod_id"], unique=False
    )
    op.create_index(
        op.f("ix_user_active_mods_user_id"), "user_active_mods", ["user_id"], unique=False
    )
    op.create_index(
        "ix_user_active_mods_user_order",
        "user_active_mods",
        ["user_id", "is_active", "priority_order"],
        unique=False,
    )


def _create_tavern_and_llm_tables() -> None:
    """创建酒馆预设与多协议加密 LLM 渠道/模型表。"""
    c_at, u_at = _ts_columns()
    op.create_table(
        "tavern_presets",
        sa.Column("scope", sa.String(length=16), server_default="user", nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "prompts_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "prompt_order_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "sampling_params_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "regex_scripts_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "formatting_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        c_at,
        u_at,
        sa.CheckConstraint(
            "scope IN ('system', 'user')", name=op.f("ck_tavern_presets_tavern_presets_scope_valid")
        ),
        sa.CheckConstraint(
            "version >= 1", name=op.f("ck_tavern_presets_tavern_presets_version_positive")
        ),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            name=op.f("fk_tavern_presets_owner_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tavern_presets")),
    )
    op.create_index(
        op.f("ix_tavern_presets_owner_user_id"), "tavern_presets", ["owner_user_id"], unique=False
    )
    op.create_index(op.f("ix_tavern_presets_scope"), "tavern_presets", ["scope"], unique=False)
    op.create_index(
        "ix_tavern_presets_scope_owner",
        "tavern_presets",
        ["scope", "owner_user_id", "is_active"],
        unique=False,
    )

    c_at, u_at = _ts_columns()
    op.create_table(
        "llm_providers",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("provider_type", sa.String(length=24), nullable=False),
        sa.Column("base_url", sa.String(length=500), nullable=False),
        sa.Column("encrypted_api_key", sa.Text(), server_default="", nullable=False),
        sa.Column("api_key_masked", sa.String(length=64), server_default="", nullable=False),
        sa.Column(
            "custom_headers_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("timeout_seconds", sa.Integer(), server_default="60", nullable=False),
        sa.Column(
            "allow_local_ollama", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("priority", sa.Integer(), server_default="100", nullable=False),
        sa.Column(
            "last_health_status", sa.String(length=16), server_default="unknown", nullable=False
        ),
        sa.Column("last_health_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        c_at,
        u_at,
        sa.CheckConstraint(
            "provider_type IN ('openai', 'anthropic', 'gemini', 'ollama')",
            name=op.f("ck_llm_providers_llm_providers_type_valid"),
        ),
        sa.CheckConstraint(
            "timeout_seconds >= 5 AND timeout_seconds <= 300",
            name=op.f("ck_llm_providers_llm_providers_timeout_range"),
        ),
        sa.CheckConstraint(
            "last_health_status IN ('unknown', 'healthy', 'degraded', 'down')",
            name=op.f("ck_llm_providers_llm_providers_health_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_llm_providers")),
        sa.UniqueConstraint("name", name=op.f("uq_llm_providers_name")),
    )
    op.create_index(
        op.f("ix_llm_providers_is_active"), "llm_providers", ["is_active"], unique=False
    )
    op.create_index(
        op.f("ix_llm_providers_provider_type"), "llm_providers", ["provider_type"], unique=False
    )

    c_at, u_at = _ts_columns()
    op.create_table(
        "llm_models",
        sa.Column("provider_id", sa.Uuid(), nullable=False),
        sa.Column("model_key", sa.String(length=120), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("tier", sa.String(length=24), server_default="standard", nullable=False),
        sa.Column("currency", sa.String(length=16), server_default="star", nullable=False),
        sa.Column("cost_per_turn", sa.Integer(), server_default="10", nullable=False),
        sa.Column("input_price_per_1k", sa.Integer(), server_default="1", nullable=False),
        sa.Column("output_price_per_1k", sa.Integer(), server_default="2", nullable=False),
        sa.Column("context_window", sa.Integer(), server_default="32768", nullable=False),
        sa.Column("max_output_tokens", sa.Integer(), server_default="4096", nullable=False),
        sa.Column(
            "supports_reasoning", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "supports_embedding", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("is_public", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("default_preset_id", sa.Uuid(), nullable=True),
        sa.Column("sort_order", sa.Integer(), server_default="100", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        c_at,
        u_at,
        sa.CheckConstraint(
            "tier IN ('free', 'standard', 'pro', 'reasoning')",
            name=op.f("ck_llm_models_llm_models_tier_valid"),
        ),
        sa.CheckConstraint(
            "currency IN ('star', 'moon')", name=op.f("ck_llm_models_llm_models_currency_valid")
        ),
        sa.CheckConstraint(
            "cost_per_turn >= 0", name=op.f("ck_llm_models_llm_models_cost_non_negative")
        ),
        sa.CheckConstraint(
            "input_price_per_1k >= 0", name=op.f("ck_llm_models_llm_models_in_price_non_negative")
        ),
        sa.CheckConstraint(
            "output_price_per_1k >= 0",
            name=op.f("ck_llm_models_llm_models_out_price_non_negative"),
        ),
        sa.CheckConstraint("context_window >= 1024", name=op.f("ck_llm_models_llm_models_ctx_min")),
        sa.CheckConstraint(
            "max_output_tokens >= 128", name=op.f("ck_llm_models_llm_models_max_out_min")
        ),
        sa.ForeignKeyConstraint(
            ["default_preset_id"],
            ["tavern_presets.id"],
            name=op.f("fk_llm_models_default_preset_id_tavern_presets"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["provider_id"],
            ["llm_providers.id"],
            name=op.f("fk_llm_models_provider_id_llm_providers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_llm_models")),
        sa.UniqueConstraint("provider_id", "model_key", name="uq_llm_models_provider_key"),
    )
    op.create_index(
        op.f("ix_llm_models_default_preset_id"), "llm_models", ["default_preset_id"], unique=False
    )
    op.create_index(op.f("ix_llm_models_is_enabled"), "llm_models", ["is_enabled"], unique=False)
    op.create_index(op.f("ix_llm_models_is_public"), "llm_models", ["is_public"], unique=False)
    op.create_index(op.f("ix_llm_models_provider_id"), "llm_models", ["provider_id"], unique=False)
    op.create_index(
        "ix_llm_models_public_enabled_sort",
        "llm_models",
        ["is_public", "is_enabled", "sort_order"],
        unique=False,
    )


def _create_chat_tables() -> None:
    """创建对话会话、DAG 分支树、消息节点、38 变量主控台与 6-Tab 状态机表。"""
    c_at, u_at = _ts_columns()
    op.create_table(
        "chat_sessions",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("character_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=160), server_default="", nullable=False),
        sa.Column("active_branch_id", sa.Uuid(), nullable=True),
        sa.Column("model_id", sa.Uuid(), nullable=True),
        sa.Column("preset_id", sa.Uuid(), nullable=True),
        sa.Column(
            "mounted_worldbook_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("message_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_pinned", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_archived", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        c_at,
        u_at,
        sa.CheckConstraint(
            "message_count >= 0", name=op.f("ck_chat_sessions_chat_sessions_msg_cnt_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["character_id"],
            ["characters.id"],
            name=op.f("fk_chat_sessions_character_id_characters"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["model_id"],
            ["llm_models.id"],
            name=op.f("fk_chat_sessions_model_id_llm_models"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["preset_id"],
            ["tavern_presets.id"],
            name=op.f("fk_chat_sessions_preset_id_tavern_presets"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_chat_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_sessions")),
    )
    op.create_index(
        op.f("ix_chat_sessions_active_branch_id"),
        "chat_sessions",
        ["active_branch_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_chat_sessions_character_id"), "chat_sessions", ["character_id"], unique=False
    )
    op.create_index(op.f("ix_chat_sessions_model_id"), "chat_sessions", ["model_id"], unique=False)
    op.create_index(
        op.f("ix_chat_sessions_preset_id"), "chat_sessions", ["preset_id"], unique=False
    )
    op.create_index(op.f("ix_chat_sessions_user_id"), "chat_sessions", ["user_id"], unique=False)
    op.create_index(
        "ix_chat_sessions_user_active",
        "chat_sessions",
        ["user_id", "is_archived", "last_message_at"],
        unique=False,
    )

    c_at, u_at = _ts_columns()
    op.create_table(
        "story_branches",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), server_default="主线剧情", nullable=False),
        sa.Column("parent_branch_id", sa.Uuid(), nullable=True),
        sa.Column("fork_message_id", sa.Uuid(), nullable=True),
        sa.Column("head_message_id", sa.Uuid(), nullable=True),
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        c_at,
        u_at,
        sa.CheckConstraint(
            "status IN ('active', 'archived')",
            name=op.f("ck_story_branches_story_branches_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["parent_branch_id"],
            ["story_branches.id"],
            name=op.f("fk_story_branches_parent_branch_id_story_branches"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["chat_sessions.id"],
            name=op.f("fk_story_branches_session_id_chat_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_story_branches")),
    )
    op.create_index(
        op.f("ix_story_branches_fork_message_id"),
        "story_branches",
        ["fork_message_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_story_branches_head_message_id"),
        "story_branches",
        ["head_message_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_story_branches_parent_branch_id"),
        "story_branches",
        ["parent_branch_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_story_branches_session_id"), "story_branches", ["session_id"], unique=False
    )
    op.create_index(
        "ix_story_branches_session_created",
        "story_branches",
        ["session_id", "created_at"],
        unique=False,
    )

    c_at, u_at = _ts_columns()
    op.create_table(
        "chat_messages",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=False),
        sa.Column("parent_message_id", sa.Uuid(), nullable=True),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), server_default="", nullable=False),
        sa.Column("thinking_content", sa.Text(), server_default="", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="completed", nullable=False),
        sa.Column("finish_reason", sa.String(length=32), server_default="", nullable=False),
        sa.Column("model_key", sa.String(length=120), server_default="", nullable=False),
        sa.Column("input_tokens", sa.Integer(), server_default="0", nullable=False),
        sa.Column("output_tokens", sa.Integer(), server_default="0", nullable=False),
        sa.Column("charged_currency", sa.String(length=16), server_default="star", nullable=False),
        sa.Column("charged_amount", sa.Integer(), server_default="0", nullable=False),
        sa.Column("run_id", sa.String(length=64), server_default="", nullable=False),
        sa.Column(
            "context_trace_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        c_at,
        u_at,
        sa.CheckConstraint(
            "role IN ('system', 'user', 'assistant')",
            name=op.f("ck_chat_messages_chat_messages_role_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('streaming', 'completed', 'aborted', 'failed')",
            name=op.f("ck_chat_messages_chat_messages_status_valid"),
        ),
        sa.CheckConstraint(
            "input_tokens >= 0", name=op.f("ck_chat_messages_chat_messages_in_tokens_non_negative")
        ),
        sa.CheckConstraint(
            "output_tokens >= 0",
            name=op.f("ck_chat_messages_chat_messages_out_tokens_non_negative"),
        ),
        sa.CheckConstraint(
            "charged_currency IN ('star', 'moon')",
            name=op.f("ck_chat_messages_chat_messages_currency_valid"),
        ),
        sa.CheckConstraint(
            "charged_amount >= 0",
            name=op.f("ck_chat_messages_chat_messages_charged_non_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"],
            ["story_branches.id"],
            name=op.f("fk_chat_messages_branch_id_story_branches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["parent_message_id"],
            ["chat_messages.id"],
            name=op.f("fk_chat_messages_parent_message_id_chat_messages"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["chat_sessions.id"],
            name=op.f("fk_chat_messages_session_id_chat_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_messages")),
    )
    op.create_index(
        op.f("ix_chat_messages_branch_id"), "chat_messages", ["branch_id"], unique=False
    )
    op.create_index(
        op.f("ix_chat_messages_parent_message_id"),
        "chat_messages",
        ["parent_message_id"],
        unique=False,
    )
    op.create_index(op.f("ix_chat_messages_run_id"), "chat_messages", ["run_id"], unique=False)
    op.create_index(
        op.f("ix_chat_messages_session_id"), "chat_messages", ["session_id"], unique=False
    )
    op.create_index(
        "ix_chat_messages_session_branch_created",
        "chat_messages",
        ["session_id", "branch_id", "created_at"],
        unique=False,
    )

    c_at, u_at = _ts_columns()
    op.create_table(
        "chat_control_panels",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("user_name", sa.String(length=80), server_default="旅人", nullable=False),
        sa.Column("user_persona", sa.Text(), server_default="", nullable=False),
        sa.Column("custom_prompt", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "variables_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "memory_blocks_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "text_replacements_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("bgm_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("tts_voice", sa.String(length=64), server_default="", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        c_at,
        u_at,
        sa.CheckConstraint(
            "version >= 1", name=op.f("ck_chat_control_panels_chat_control_panel_version_positive")
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["chat_sessions.id"],
            name=op.f("fk_chat_control_panels_session_id_chat_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("session_id", name=op.f("pk_chat_control_panels")),
    )

    c_at, u_at = _ts_columns()
    op.create_table(
        "chat_narrative_states",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("turn_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "time_location_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "protagonist_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "relationships_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "inventory_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "quests_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "events_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        c_at,
        u_at,
        sa.CheckConstraint(
            "turn_count >= 0",
            name=op.f("ck_chat_narrative_states_chat_narrative_turn_non_negative"),
        ),
        sa.CheckConstraint(
            "version >= 1", name=op.f("ck_chat_narrative_states_chat_narrative_version_positive")
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["chat_sessions.id"],
            name=op.f("fk_chat_narrative_states_session_id_chat_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("session_id", name=op.f("pk_chat_narrative_states")),
    )
    op.create_index(
        op.f("ix_chat_narrative_states_branch_id"),
        "chat_narrative_states",
        ["branch_id"],
        unique=False,
    )


def upgrade() -> None:
    """升级创建全部内容、叙事、世界书、Mod、酒馆与多协议 LLM 业务表。"""
    _create_character_tables()
    _create_worldbook_and_mod_tables()
    _create_tavern_and_llm_tables()
    _create_chat_tables()
    _apply_runtime_role_grants()


def downgrade() -> None:
    """按外键依赖严格逆序回滚全部新增业务表与向量索引。"""
    op.drop_index(op.f("ix_chat_narrative_states_branch_id"), table_name="chat_narrative_states")
    op.drop_table("chat_narrative_states")
    op.drop_table("chat_control_panels")

    op.drop_index("ix_chat_messages_session_branch_created", table_name="chat_messages")
    op.drop_index(op.f("ix_chat_messages_session_id"), table_name="chat_messages")
    op.drop_index(op.f("ix_chat_messages_run_id"), table_name="chat_messages")
    op.drop_index(op.f("ix_chat_messages_parent_message_id"), table_name="chat_messages")
    op.drop_index(op.f("ix_chat_messages_branch_id"), table_name="chat_messages")
    op.drop_table("chat_messages")

    op.drop_index("ix_story_branches_session_created", table_name="story_branches")
    op.drop_index(op.f("ix_story_branches_session_id"), table_name="story_branches")
    op.drop_index(op.f("ix_story_branches_parent_branch_id"), table_name="story_branches")
    op.drop_index(op.f("ix_story_branches_head_message_id"), table_name="story_branches")
    op.drop_index(op.f("ix_story_branches_fork_message_id"), table_name="story_branches")
    op.drop_table("story_branches")

    op.drop_index("ix_chat_sessions_user_active", table_name="chat_sessions")
    op.drop_index(op.f("ix_chat_sessions_user_id"), table_name="chat_sessions")
    op.drop_index(op.f("ix_chat_sessions_preset_id"), table_name="chat_sessions")
    op.drop_index(op.f("ix_chat_sessions_model_id"), table_name="chat_sessions")
    op.drop_index(op.f("ix_chat_sessions_character_id"), table_name="chat_sessions")
    op.drop_index(op.f("ix_chat_sessions_active_branch_id"), table_name="chat_sessions")
    op.drop_table("chat_sessions")

    op.drop_index("ix_llm_models_public_enabled_sort", table_name="llm_models")
    op.drop_index(op.f("ix_llm_models_provider_id"), table_name="llm_models")
    op.drop_index(op.f("ix_llm_models_is_public"), table_name="llm_models")
    op.drop_index(op.f("ix_llm_models_is_enabled"), table_name="llm_models")
    op.drop_index(op.f("ix_llm_models_default_preset_id"), table_name="llm_models")
    op.drop_table("llm_models")

    op.drop_index(op.f("ix_llm_providers_provider_type"), table_name="llm_providers")
    op.drop_index(op.f("ix_llm_providers_is_active"), table_name="llm_providers")
    op.drop_table("llm_providers")

    op.drop_index("ix_tavern_presets_scope_owner", table_name="tavern_presets")
    op.drop_index(op.f("ix_tavern_presets_scope"), table_name="tavern_presets")
    op.drop_index(op.f("ix_tavern_presets_owner_user_id"), table_name="tavern_presets")
    op.drop_table("tavern_presets")

    op.drop_index("ix_user_active_mods_user_order", table_name="user_active_mods")
    op.drop_index(op.f("ix_user_active_mods_user_id"), table_name="user_active_mods")
    op.drop_index(op.f("ix_user_active_mods_mod_id"), table_name="user_active_mods")
    op.drop_table("user_active_mods")

    op.drop_index(op.f("ix_user_mod_purchases_user_id"), table_name="user_mod_purchases")
    op.drop_index(op.f("ix_user_mod_purchases_transaction_id"), table_name="user_mod_purchases")
    op.drop_index(op.f("ix_user_mod_purchases_mod_id"), table_name="user_mod_purchases")
    op.drop_table("user_mod_purchases")

    op.drop_index("ix_mod_items_status_category", table_name="mod_items")
    op.drop_index(op.f("ix_mod_items_status"), table_name="mod_items")
    op.drop_index(op.f("ix_mod_items_creator_id"), table_name="mod_items")
    op.drop_index(op.f("ix_mod_items_category"), table_name="mod_items")
    op.drop_table("mod_items")

    op.execute(sa.text("DROP INDEX IF EXISTS ix_world_book_entries_embedding_hnsw"))
    op.drop_index("ix_wb_entries_book_enabled_order", table_name="world_book_entries")
    op.drop_index(op.f("ix_world_book_entries_world_book_id"), table_name="world_book_entries")
    op.drop_table("world_book_entries")

    op.drop_index("ix_world_books_owner_public", table_name="world_books")
    op.drop_index(op.f("ix_world_books_owner_user_id"), table_name="world_books")
    op.drop_index(op.f("ix_world_books_is_public"), table_name="world_books")
    op.drop_index(op.f("ix_world_books_character_id"), table_name="world_books")
    op.drop_table("world_books")

    op.drop_index(op.f("ix_character_follows_follower_id"), table_name="character_follows")
    op.drop_index(op.f("ix_character_follows_creator_id"), table_name="character_follows")
    op.drop_table("character_follows")

    op.drop_index("ix_char_comments_char_created", table_name="character_comments")
    op.drop_index(op.f("ix_character_comments_user_id"), table_name="character_comments")
    op.drop_index(op.f("ix_character_comments_parent_id"), table_name="character_comments")
    op.drop_index(op.f("ix_character_comments_character_id"), table_name="character_comments")
    op.drop_table("character_comments")

    op.drop_index(op.f("ix_character_interactions_user_id"), table_name="character_interactions")
    op.drop_index(
        op.f("ix_character_interactions_character_id"), table_name="character_interactions"
    )
    op.drop_table("character_interactions")

    op.drop_index(op.f("ix_character_metrics_hot_score"), table_name="character_metrics")
    op.drop_table("character_metrics")

    op.drop_index("ix_characters_status_created", table_name="characters")
    op.drop_index("ix_characters_creator_status", table_name="characters")
    op.drop_index(op.f("ix_characters_status"), table_name="characters")
    op.drop_index(op.f("ix_characters_name"), table_name="characters")
    op.drop_index(op.f("ix_characters_creator_id"), table_name="characters")
    op.drop_index(op.f("ix_characters_category"), table_name="characters")
    op.drop_table("characters")
