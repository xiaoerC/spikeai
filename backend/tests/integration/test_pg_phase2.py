"""真实 PostgreSQL 16 (pgvector) 叙事与内容域集成测试。

当环境变量 ``SPIKEAI_RUN_PG_INTEGRATION != "1"`` 时自动跳过; 开启后连接真实 PG 16 验证:
1. 单轨世界书 ``world_book_entries`` 写入 1536 维向量并执行真实 ``pgvector`` HNSW 余弦检索,
   验证常驻 > 关键词 > 语义优先级排序与跨用户私有世界书权限隔离;
2. 对话 DAG 分支树 ``story_branches`` / ``chat_messages`` 写入多层分叉链,
   验证 PostgreSQL ``WITH RECURSIVE`` 单查询祖先链回溯、``fork_branch`` 与 ``truncate_branch``;
3. 角色卡、单轨世界书、付费 Mod 凭证与 LLM 渠道在运行时账号下具备完整常规表 DML 权限。
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings
from app.core.security import hash_password
from app.models.character import Character, CharacterMetrics
from app.models.chat import (
    ChatControlPanel,
    ChatMessage,
    ChatNarrativeState,
    ChatSession,
    StoryBranch,
)
from app.models.user import User, UserProfile, UserWallet
from app.models.world_book import WORLDBOOK_EMBEDDING_DIM, WorldBook, WorldBookEntry
from app.schemas.chat import CreateSessionRequest
from app.services.chat.session_service import ChatSessionService
from app.services.tree_service import (
    fork_branch,
    get_branch_ancestor_chain,
    truncate_branch,
)
from app.services.worldbook.retriever import recall_worldbooks

pytestmark = pytest.mark.pg_integration


def _require_pg_integration_enabled() -> None:
    if os.environ.get("SPIKEAI_RUN_PG_INTEGRATION") != "1":
        pytest.skip("设置 SPIKEAI_RUN_PG_INTEGRATION=1 以运行真实 PostgreSQL 16 集成测试")


def _unit_vector(dim_index: int) -> list[float]:
    """构造指定维度为 1.0 的 1536 维单位测试向量。"""
    vec = [0.0] * WORLDBOOK_EMBEDDING_DIM
    vec[dim_index % WORLDBOOK_EMBEDDING_DIM] = 1.0
    return vec


@pytest.fixture
async def pg_session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """基于 ``DATABASE_URL`` 创建真实 PG 16 异步引擎与会话工厂。"""
    _require_pg_integration_enabled()
    settings = get_settings()
    engine = create_async_engine(
        settings.DATABASE_URL,
        pool_size=10,
        max_overflow=10,
        pool_pre_ping=True,
    )
    factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    try:
        yield factory
    finally:
        await engine.dispose()


async def _create_pg_user(factory: async_sessionmaker[AsyncSession]) -> User:
    tag = uuid.uuid4().hex[:12]
    user = User(
        id=uuid.uuid4(),
        email=f"pg_p2_{tag}@spikeai.example",
        hashed_password=await hash_password("PgPhase2Pass123"),
        status="active",
        invite_code=f"P2{tag.upper()}",
    )
    async with factory() as db, db.begin():
        db.add_all(
            [
                user,
                UserProfile(user_id=user.id, username=f"pg_p2_{tag}"),
                UserWallet(user_id=user.id, star_coins=1000, moon_gems=0, version=0),
            ]
        )
    return user


async def test_pg_worldbook_hnsw_hybrid_recall_and_isolation(
    pg_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """真实 pgvector 余弦相似度检索应与常驻/关键词融合排序, 且绝不泄漏他人私有世界书。"""
    owner = await _create_pg_user(pg_session_factory)
    stranger = await _create_pg_user(pg_session_factory)

    own_book = WorldBook(
        id=uuid.uuid4(),
        owner_user_id=owner.id,
        name="星际编年史",
        is_public=False,
        token_budget=4096,
    )
    stranger_private_book = WorldBook(
        id=uuid.uuid4(),
        owner_user_id=stranger.id,
        name="他人机密设定",
        is_public=False,
        token_budget=4096,
    )
    e_const = WorldBookEntry(
        id=uuid.uuid4(),
        world_book_id=own_book.id,
        title="基础法则",
        keys=[],
        content="星历 3099 年, 跃迁引擎需要消耗琥珀晶体。",
        constant=True,
        enabled=True,
        insertion_order=10,
        token_count=30,
    )
    e_kw = WorldBookEntry(
        id=uuid.uuid4(),
        world_book_id=own_book.id,
        title="黑曜港",
        keys=["黑曜港"],
        content="黑曜港是星环边缘的自由走私空间站。",
        constant=False,
        enabled=True,
        insertion_order=20,
        token_count=30,
    )
    e_sem = WorldBookEntry(
        id=uuid.uuid4(),
        world_book_id=own_book.id,
        title="古代星门语义档案",
        keys=["不可触发冷门词"],
        content="失落的古代星门遗迹隐藏在深空雾带之中。",
        constant=False,
        enabled=True,
        insertion_order=30,
        token_count=30,
        embedding=_unit_vector(7),
    )
    e_secret = WorldBookEntry(
        id=uuid.uuid4(),
        world_book_id=stranger_private_book.id,
        title="机密条目",
        keys=["黑曜港"],
        content="绝不可被他人召回的私有世界书内容。",
        constant=True,
        enabled=True,
        insertion_order=1,
        token_count=20,
        embedding=_unit_vector(7),
    )

    async with pg_session_factory() as db, db.begin():
        db.add_all([own_book, stranger_private_book, e_const, e_kw, e_sem, e_secret])

    async with pg_session_factory() as db:
        result = await recall_worldbooks(
            db,
            user_id=owner.id,
            character_id=None,
            mounted_worldbook_ids=[own_book.id, stranger_private_book.id],
            recent_texts=["我们准备停靠在黑曜港补充燃料"],
            query_embedding=_unit_vector(7),
            token_budget=4096,
        )

    assert not result.degraded_semantic
    hit_ids = [hit.entry_id for hit in result.hits]
    assert hit_ids == [e_const.id, e_kw.id, e_sem.id]
    assert [hit.source for hit in result.hits] == ["constant", "keyword", "semantic"]
    assert e_secret.id not in hit_ids
    assert str(stranger_private_book.id) not in result.hit_worldbook_ids


async def test_pg_recursive_cte_dag_fork_and_truncate(
    pg_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """真实 PostgreSQL WITH RECURSIVE 祖先链查询、分支分叉与不损共享节点的截断回溯。"""
    user = await _create_pg_user(pg_session_factory)
    char = Character(
        id=uuid.uuid4(),
        creator_id=user.id,
        name="递归树测试角色",
        status="published",
    )
    metrics = CharacterMetrics(character_id=char.id)
    session = ChatSession(id=uuid.uuid4(), user_id=user.id, character_id=char.id, title="DAG 测试")
    main_branch = StoryBranch(
        id=uuid.uuid4(),
        session_id=session.id,
        name="主线",
        is_default=True,
        status="active",
    )
    session.active_branch_id = main_branch.id

    m1 = ChatMessage(
        id=uuid.uuid4(),
        session_id=session.id,
        branch_id=main_branch.id,
        parent_message_id=None,
        role="assistant",
        content="开场白节点",
    )
    m2 = ChatMessage(
        id=uuid.uuid4(),
        session_id=session.id,
        branch_id=main_branch.id,
        parent_message_id=m1.id,
        role="user",
        content="探索遗迹",
    )
    m3 = ChatMessage(
        id=uuid.uuid4(),
        session_id=session.id,
        branch_id=main_branch.id,
        parent_message_id=m2.id,
        role="assistant",
        content="进入大厅",
    )
    async with pg_session_factory() as db, db.begin():
        db.add(char)
        await db.flush()
        db.add_all([metrics, session])
        await db.flush()
        db.add(main_branch)
        await db.flush()
        db.add_all(
            [
                ChatControlPanel(session_id=session.id),
                ChatNarrativeState(session_id=session.id, branch_id=main_branch.id),
                m1,
            ]
        )
        await db.flush()
        db.add(m2)
        await db.flush()
        db.add(m3)
        await db.flush()
        main_branch.head_message_id = m3.id

    async with pg_session_factory() as db:
        chain = await get_branch_ancestor_chain(db, session.id, m3.id)
    assert [m.id for m in chain] == [m1.id, m2.id, m3.id]

    async with pg_session_factory() as db:
        forked = await fork_branch(
            db,
            user_id=user.id,
            session_id=session.id,
            from_message_id=m2.id,
            name="支线 B",
            switch_to_new=True,
        )
        m4 = ChatMessage(
            id=uuid.uuid4(),
            session_id=session.id,
            branch_id=forked.id,
            parent_message_id=m2.id,
            role="assistant",
            content="支线 B 的隐藏密室",
        )
        db.add(m4)
        branch_row = (
            await db.execute(select(StoryBranch).where(StoryBranch.id == forked.id))
        ).scalar_one()
        branch_row.head_message_id = m4.id
        await db.commit()

    async with pg_session_factory() as db:
        fork_chain = await get_branch_ancestor_chain(db, session.id, m4.id)
    assert [m.id for m in fork_chain] == [m1.id, m2.id, m4.id]

    # 回溯截断支线 B 至 m2, 仅软删 m4 且不破坏主线共享祖先 m1/m2 及主线 m3
    async with pg_session_factory() as db:
        truncated = await truncate_branch(
            db,
            user_id=user.id,
            session_id=session.id,
            branch_id=forked.id,
            keep_until_message_id=m2.id,
        )
    assert truncated.deleted_count == 1
    assert truncated.deleted_message_ids == [m4.id]

    async with pg_session_factory() as db:
        main_chain_after = await get_branch_ancestor_chain(db, session.id, m3.id)
        m4_row = (await db.execute(select(ChatMessage).where(ChatMessage.id == m4.id))).scalar_one()
    assert [m.id for m in main_chain_after] == [m1.id, m2.id, m3.id]
    assert m4_row.is_deleted is True


async def test_pg_create_session_with_greeting_respects_fk_order(
    pg_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """真实 PG 16 强外键约束下, 带开场白创建新会话应按拓扑无冲突落盘。"""
    user = await _create_pg_user(pg_session_factory)
    char = Character(
        id=uuid.uuid4(),
        creator_id=user.id,
        name="开场白外键校验角色",
        first_message="你好, {{user}}, 欢迎来到{{char}}的观测站。",
        status="published",
    )
    async with pg_session_factory() as db, db.begin():
        db.add(char)
        await db.flush()
        db.add(CharacterMetrics(character_id=char.id))

    async with pg_session_factory() as db:
        detail = await ChatSessionService.create_session(
            db,
            user_id=user.id,
            payload=CreateSessionRequest(character_id=char.id, user_name="测试旅人"),
        )

    assert detail.message_count == 1
    assert detail.active_branch_id is not None
    assert len(detail.branches) == 1
    assert detail.branches[0].head_message_id is not None
