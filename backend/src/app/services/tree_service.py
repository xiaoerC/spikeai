"""DAG 剧情分支树领域引擎。

提供基于 PostgreSQL ``WITH RECURSIVE`` 单次查询的有序祖先链回溯、面向 React Flow + Dagre
的纯 Python DAG 拓扑构建, 以及支持跨分支共享祖先保护的分叉 (Fork)、截断回溯 (Truncate)、
分支切换、重命名与归档能力。

Usage:
    from app.services.tree_service import (
        build_dag_topology,
        fork_branch,
        get_branch_ancestor_chain,
        truncate_branch,
    )
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Final, cast

from sqlalchemy import literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestException, ForbiddenException, NotFoundException
from app.models.chat import ChatMessage, ChatSession, StoryBranch
from app.schemas.chat import (
    DagEdgeData,
    DagNodeData,
    MessageRole,
    MessageStatus,
    StoryBranchData,
    StoryDagData,
    TruncateBranchData,
)

MAX_DAG_DEPTH: Final[int] = 5000
_SUMMARY_MAX_LEN: Final[int] = 80


def _summarize_message(content: str) -> str:
    """将消息正文压缩为单行摘要供 DAG 节点卡片展示。"""
    compact = " ".join(content.split()).strip()
    return compact if len(compact) <= _SUMMARY_MAX_LEN else f"{compact[: _SUMMARY_MAX_LEN - 3]}..."


def resolve_ancestor_chain_in_memory(
    messages: Sequence[ChatMessage],
    head_message_id: uuid.UUID | None,
    *,
    max_depth: int = MAX_DAG_DEPTH,
) -> list[ChatMessage]:
    """在纯内存中沿 ``parent_message_id`` 回溯祖先链 (带防环保护与深度上限)。"""
    if head_message_id is None:
        return []
    by_id = {msg.id: msg for msg in messages if not msg.is_deleted}
    chain_rev: list[ChatMessage] = []
    visited: set[uuid.UUID] = set()
    curr_id: uuid.UUID | None = head_message_id

    while curr_id is not None and len(chain_rev) < max_depth:
        if curr_id in visited:
            break
        if (node := by_id.get(curr_id)) is None:
            break
        visited.add(curr_id)
        chain_rev.append(node)
        curr_id = node.parent_message_id
    chain_rev.reverse()
    return chain_rev


async def get_branch_ancestor_chain(
    db: AsyncSession,
    session_id: uuid.UUID,
    head_message_id: uuid.UUID | None,
    *,
    max_depth: int = MAX_DAG_DEPTH,
) -> list[ChatMessage]:
    """通过 PostgreSQL 递归 CTE 单次查询回溯根到 ``head_message_id`` 的有序祖先链。"""
    if head_message_id is None:
        return []

    depth_cap = max(1, min(max_depth, MAX_DAG_DEPTH))
    base_cte = (
        select(
            ChatMessage.id.label("id"),
            ChatMessage.parent_message_id.label("parent_message_id"),
            literal(0).label("depth"),
        )
        .where(
            ChatMessage.id == head_message_id,
            ChatMessage.session_id == session_id,
            ChatMessage.is_deleted.is_(False),
        )
        .cte(name="branch_ancestor_cte", recursive=True)
    )
    recursive_step = (
        select(
            ChatMessage.id.label("id"),
            ChatMessage.parent_message_id.label("parent_message_id"),
            (base_cte.c.depth + 1).label("depth"),
        )
        .join(base_cte, ChatMessage.id == base_cte.c.parent_message_id)
        .where(
            ChatMessage.session_id == session_id,
            ChatMessage.is_deleted.is_(False),
            base_cte.c.depth < depth_cap,
            ChatMessage.id != base_cte.c.id,
        )
    )
    ancestor_cte = base_cte.union_all(recursive_step)
    stmt = (
        select(ChatMessage)
        .join(ancestor_cte, ChatMessage.id == ancestor_cte.c.id)
        .order_by(ancestor_cte.c.depth.desc())
    )
    rows = list((await db.execute(stmt)).scalars().all())
    deduped: list[ChatMessage] = []
    seen: set[uuid.UUID] = set()
    for msg in rows:
        if msg.id not in seen:
            seen.add(msg.id)
            deduped.append(msg)
    return deduped


def build_dag_topology(
    branches: Sequence[StoryBranch],
    messages: Sequence[ChatMessage],
    *,
    session_id: uuid.UUID | None = None,
    active_branch_id: uuid.UUID | None = None,
) -> StoryDagData:
    """纯 Python 构建供 React Flow + Dagre 渲染的完整剧情 DAG 节点与有向边集合。"""
    epoch = datetime.min.replace(tzinfo=UTC)
    active_messages = sorted(
        (m for m in messages if not m.is_deleted),
        key=lambda item: (item.created_at or epoch, str(item.id)),
    )
    resolved_session_id = (
        session_id
        or (branches[0].session_id if branches else None)
        or (active_messages[0].session_id if active_messages else uuid.UUID(int=0))
    )

    msg_by_id = {m.id: m for m in active_messages}
    children_map: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for msg in active_messages:
        if msg.parent_message_id is not None and msg.parent_message_id in msg_by_id:
            children_map[msg.parent_message_id].append(msg.id)

    head_names: dict[uuid.UUID, list[str]] = defaultdict(list)
    active_head_id: uuid.UUID | None = None
    for br in branches:
        if br.head_message_id is not None:
            head_names[br.head_message_id].append(br.name)
        if active_branch_id is not None and br.id == active_branch_id:
            active_head_id = br.head_message_id

    active_chain_ids = {
        m.id for m in resolve_ancestor_chain_in_memory(active_messages, active_head_id)
    }

    nodes: list[DagNodeData] = []
    edges: list[DagEdgeData] = []
    for msg in active_messages:
        parent_id = msg.parent_message_id
        parent_exists = parent_id is not None and parent_id in msg_by_id
        b_names = head_names.get(msg.id, [])
        role_val = cast(
            MessageRole,
            msg.role if msg.role in ("system", "user", "assistant") else "assistant",
        )
        status_val = cast(
            MessageStatus,
            msg.status
            if msg.status in ("streaming", "completed", "aborted", "failed")
            else "completed",
        )
        nodes.append(
            DagNodeData(
                id=str(msg.id),
                parent_id=str(parent_id) if parent_exists else None,
                branch_id=str(msg.branch_id),
                role=role_val,
                summary=_summarize_message(msg.content),
                status=status_val,
                is_leaf=(len(children_map.get(msg.id, ())) == 0),
                is_active_branch=(msg.id in active_chain_ids),
                is_branch_head=bool(b_names),
                branch_names=b_names,
                created_at=msg.created_at or datetime.now(UTC),
            )
        )
        if parent_exists and parent_id is not None:
            is_fork = (
                msg_by_id[parent_id].branch_id != msg.branch_id
                or len(children_map[parent_id]) > 1
            )
            edges.append(
                DagEdgeData(
                    id=f"{parent_id}->{msg.id}",
                    source=str(parent_id),
                    target=str(msg.id),
                    branch_id=str(msg.branch_id),
                    is_fork_edge=is_fork,
                )
            )

    sorted_branches = sorted(branches, key=lambda b: (not b.is_default, b.created_at or epoch))
    return StoryDagData(
        session_id=resolved_session_id,
        active_branch_id=active_branch_id,
        nodes=nodes,
        edges=edges,
        branches=[StoryBranchData.model_validate(b) for b in sorted_branches],
    )


async def _load_owned_session(
    db: AsyncSession, user_id: uuid.UUID, session_id: uuid.UUID
) -> ChatSession:
    """加载会话并校验当前用户归属权限。"""
    stmt = select(ChatSession).where(ChatSession.id == session_id)
    if (session := (await db.execute(stmt)).scalar_one_or_none()) is None:
        raise NotFoundException("对话会话不存在", details={"session_id": str(session_id)})
    if session.user_id != user_id:
        raise ForbiddenException("无权操作该对话会话")
    return session


async def _load_session_branch(
    db: AsyncSession, session_id: uuid.UUID, branch_id: uuid.UUID
) -> StoryBranch:
    """加载指定会话下的剧情分支。"""
    stmt = select(StoryBranch).where(
        StoryBranch.id == branch_id, StoryBranch.session_id == session_id
    )
    if (branch := (await db.execute(stmt)).scalar_one_or_none()) is None:
        raise NotFoundException("剧情分支不存在", details={"branch_id": str(branch_id)})
    return branch


async def get_session_tree(
    db: AsyncSession, user_id: uuid.UUID, session_id: uuid.UUID
) -> StoryDagData:
    """查询会话全量未删除消息与分支, 组装完整剧情 DAG 拓扑。"""
    session = await _load_owned_session(db, user_id, session_id)
    b_stmt = select(StoryBranch).where(StoryBranch.session_id == session.id)
    branches = list((await db.execute(b_stmt)).scalars().all())
    m_stmt = select(ChatMessage).where(
        ChatMessage.session_id == session.id, ChatMessage.is_deleted.is_(False)
    )
    messages = list((await db.execute(m_stmt)).scalars().all())
    return build_dag_topology(
        branches, messages, session_id=session.id, active_branch_id=session.active_branch_id
    )


async def fork_branch(
    db: AsyncSession,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    from_message_id: uuid.UUID,
    name: str,
    *,
    switch_to_new: bool = True,
    commit: bool = True,
) -> StoryBranchData:
    """从指定历史消息节点分叉创建新剧情线, 可选立即切换会话活跃分支。"""
    session = await _load_owned_session(db, user_id, session_id)
    cleaned_name = name.strip()
    if not cleaned_name or len(cleaned_name) > 120:
        raise BadRequestException("分支名称长度须在 1 至 120 字符之间")

    m_stmt = select(ChatMessage).where(
        ChatMessage.id == from_message_id,
        ChatMessage.session_id == session.id,
        ChatMessage.is_deleted.is_(False),
    )
    if (from_msg := (await db.execute(m_stmt)).scalar_one_or_none()) is None:
        raise NotFoundException(
            "分叉起点消息节点不存在",
            details={"from_message_id": str(from_message_id)},
        )

    now = datetime.now(UTC)
    new_branch = StoryBranch(
        id=uuid.uuid4(),
        session_id=session.id,
        name=cleaned_name,
        parent_branch_id=session.active_branch_id or from_msg.branch_id,
        fork_message_id=from_msg.id,
        head_message_id=from_msg.id,
        is_default=False,
        status="active",
        created_at=now,
        updated_at=now,
    )
    db.add(new_branch)
    if switch_to_new:
        session.active_branch_id = new_branch.id
        session.updated_at = now
    await db.flush()
    if commit:
        await db.commit()
    return StoryBranchData.model_validate(new_branch)


async def truncate_branch(
    db: AsyncSession,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    branch_id: uuid.UUID,
    keep_until_message_id: uuid.UUID,
    *,
    commit: bool = True,
) -> TruncateBranchData:
    """真实回溯截断: 软删除目标节点之后的独占后续消息并回退分支 head, 保护跨分支共享祖先。"""
    session = await _load_owned_session(db, user_id, session_id)
    branch = await _load_session_branch(db, session.id, branch_id)
    if branch.status != "active":
        raise BadRequestException("已归档分支不可执行截断回溯")

    b_stmt = select(StoryBranch).where(StoryBranch.session_id == session.id)
    all_branches = list((await db.execute(b_stmt)).scalars().all())
    m_stmt = select(ChatMessage).where(
        ChatMessage.session_id == session.id, ChatMessage.is_deleted.is_(False)
    )
    all_messages = list((await db.execute(m_stmt)).scalars().all())

    ancestor_chain = resolve_ancestor_chain_in_memory(all_messages, branch.head_message_id)
    chain_ids = [m.id for m in ancestor_chain]
    if keep_until_message_id not in chain_ids:
        raise BadRequestException(
            "目标截断节点不在当前分支的祖先链中",
            details={"keep_until_message_id": str(keep_until_message_id)},
        )

    keep_idx = chain_ids.index(keep_until_message_id)
    tail_ids: set[uuid.UUID] = set(chain_ids[keep_idx + 1 :])

    # 收集其他分支依赖的全部祖先、分叉点与叶节点, 严禁破坏跨分支共享节点
    protected_ids: set[uuid.UUID] = {keep_until_message_id}
    for other in all_branches:
        if other.id == branch.id:
            continue
        if other.fork_message_id is not None:
            protected_ids.add(other.fork_message_id)
        if other.head_message_id is not None:
            protected_ids.add(other.head_message_id)
            for anc in resolve_ancestor_chain_in_memory(all_messages, other.head_message_id):
                protected_ids.add(anc.id)

    children_by_parent: dict[uuid.UUID, list[ChatMessage]] = defaultdict(list)
    for msg in all_messages:
        if msg.parent_message_id is not None:
            children_by_parent[msg.parent_message_id].append(msg)

    candidate_ids: set[uuid.UUID] = set(tail_ids)
    queue: list[uuid.UUID] = [keep_until_message_id, *tail_ids]
    while queue:
        pid = queue.pop()
        for child in children_by_parent.get(pid, ()):
            if child.branch_id == branch.id and child.id not in candidate_ids:
                candidate_ids.add(child.id)
                queue.append(child.id)

    deletable_ids = candidate_ids - protected_ids
    deleted_ids: list[uuid.UUID] = []
    now = datetime.now(UTC)
    for msg in all_messages:
        if msg.id in deletable_ids:
            msg.is_deleted = True
            msg.updated_at = now
            deleted_ids.append(msg.id)

    branch.head_message_id = keep_until_message_id
    branch.updated_at = now
    if deleted_ids:
        session.message_count = max(0, session.message_count - len(deleted_ids))
        session.updated_at = now

    await db.flush()
    if commit:
        await db.commit()
    return TruncateBranchData(
        branch=StoryBranchData.model_validate(branch),
        deleted_message_ids=deleted_ids,
        deleted_count=len(deleted_ids),
    )


async def switch_branch(
    db: AsyncSession,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    branch_id: uuid.UUID,
    *,
    commit: bool = True,
) -> StoryBranchData:
    """切换会话当前活跃剧情分支。"""
    session = await _load_owned_session(db, user_id, session_id)
    branch = await _load_session_branch(db, session.id, branch_id)
    if branch.status != "active":
        raise BadRequestException("已归档分支无法直接切换为活跃分支")
    session.active_branch_id = branch.id
    session.updated_at = datetime.now(UTC)
    await db.flush()
    if commit:
        await db.commit()
    return StoryBranchData.model_validate(branch)


async def rename_branch(
    db: AsyncSession,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    branch_id: uuid.UUID,
    name: str,
    *,
    commit: bool = True,
) -> StoryBranchData:
    """重命名指定剧情分支。"""
    session = await _load_owned_session(db, user_id, session_id)
    branch = await _load_session_branch(db, session.id, branch_id)
    cleaned = name.strip()
    if not cleaned or len(cleaned) > 120:
        raise BadRequestException("分支名称长度须在 1 至 120 字符之间")
    branch.name = cleaned
    branch.updated_at = datetime.now(UTC)
    await db.flush()
    if commit:
        await db.commit()
    return StoryBranchData.model_validate(branch)


async def archive_branch(
    db: AsyncSession,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    branch_id: uuid.UUID,
    *,
    commit: bool = True,
) -> StoryBranchData:
    """归档非主线剧情分支; 若当前正处于该分支则自动切回主线默认分支。"""
    session = await _load_owned_session(db, user_id, session_id)
    branch = await _load_session_branch(db, session.id, branch_id)
    if branch.is_default:
        raise BadRequestException("默认主线分支不可归档")

    now = datetime.now(UTC)
    branch.status = "archived"
    branch.updated_at = now
    if session.active_branch_id == branch.id:
        default_stmt = select(StoryBranch).where(
            StoryBranch.session_id == session.id, StoryBranch.is_default.is_(True)
        )
        default_branch = (await db.execute(default_stmt)).scalar_one_or_none()
        session.active_branch_id = default_branch.id if default_branch is not None else None
        session.updated_at = now

    await db.flush()
    if commit:
        await db.commit()
    return StoryBranchData.model_validate(branch)


async def update_branch(
    db: AsyncSession,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    branch_id: uuid.UUID,
    *,
    name: str | None = None,
    status: str | None = None,
    commit: bool = True,
) -> StoryBranchData:
    """统一更新分支名称或归档状态。"""
    if name is None and status is None:
        raise BadRequestException("至少需提供 name 或 status 之一")
    if status == "archived":
        if name is not None:
            await rename_branch(db, user_id, session_id, branch_id, name, commit=False)
        return await archive_branch(db, user_id, session_id, branch_id, commit=commit)

    session = await _load_owned_session(db, user_id, session_id)
    branch = await _load_session_branch(db, session.id, branch_id)
    if name is not None:
        cleaned = name.strip()
        if not cleaned or len(cleaned) > 120:
            raise BadRequestException("分支名称长度须在 1 至 120 字符之间")
        branch.name = cleaned
    if status == "active":
        branch.status = "active"
    branch.updated_at = datetime.now(UTC)
    await db.flush()
    if commit:
        await db.commit()
    return StoryBranchData.model_validate(branch)


__all__ = [
    "MAX_DAG_DEPTH", "archive_branch", "build_dag_topology", "fork_branch",
    "get_branch_ancestor_chain", "get_session_tree", "rename_branch",
    "resolve_ancestor_chain_in_memory", "switch_branch", "truncate_branch", "update_branch",
]
