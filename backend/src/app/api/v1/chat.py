"""C 端角色对话会话、DAG 剧情分支树、主控台、状态机与三段短事务 SSE 路由。

所有 JSON 端点返回具名 ``ApiResponse[T]`` 或 ``ApiResponse[PaginatedData[T]]``;
流式对话端点在进入 ``StreamingResponse`` 前即完成认证与 Stage 1 短事务提交,
确保 Stage 2 推流全程零数据库连接占用。

Usage:
    from app.api.v1.chat import router as chat_router
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.audit import extract_request_id
from app.core.database import get_async_db, get_session_factory
from app.core.errors import UnauthorizedException
from app.core.response import ApiResponse, PaginatedData, ok
from app.core.security import (
    decode_client_access_token,
    get_current_user,
    http_bearer,
    is_jti_revoked,
)
from app.models.user import User
from app.schemas.chat import (
    ChatMessageListData,
    ChatSessionActivityData,
    ChatSessionDetailData,
    ChatSessionSummaryData,
    ChatStreamRequest,
    ControlPanelData,
    ControlPanelUpdateRequest,
    CreateSessionRequest,
    DeleteResultData,
    ForkBranchRequest,
    NarrativeStateData,
    NarrativeStateUpdateRequest,
    StopStreamData,
    StoryBranchData,
    StoryDagData,
    TruncateBranchData,
    TruncateBranchRequest,
    UpdateBranchRequest,
    UpdateSessionRequest,
)
from app.services.chat.session_service import ChatSessionService
from app.services.chat.stream_orchestrator import (
    StreamRuntimeDeps,
    build_default_stream_deps,
    prepare_stream_stage1,
    request_stop_stream,
    stream_prepared_chat,
    validate_chat_idempotency_key,
)
from app.services.tree_service import (
    fork_branch,
    get_session_tree,
    switch_branch,
    truncate_branch,
    update_branch,
)

router = APIRouter(prefix="/chat", tags=["chat"])
CurrentUserDep = Annotated[User, Depends(get_current_user)]
DbDep = Annotated[AsyncSession, Depends(get_async_db)]


def _request_id(request: Request) -> str | None:
    """提取请求链路追踪 ID, 空值归一为 None。"""
    return extract_request_id(request) or None


def get_stream_session_factory() -> async_sessionmaker[AsyncSession]:
    """提供三段短事务 SSE 专用异步会话工厂 (可被测试覆盖注入)。"""
    return get_session_factory()


def get_stream_runtime_deps() -> StreamRuntimeDeps:
    """提供流式对话运行时依赖容器 (可被测试覆盖注入)。"""
    return build_default_stream_deps()


def require_chat_idempotency_key(
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> str:
    """强制读取并校验流式对话 ``Idempotency-Key`` 请求头。"""
    return validate_chat_idempotency_key(idempotency_key)


async def authenticate_stream_user(
    auth: Annotated[HTTPAuthorizationCredentials | None, Depends(http_bearer)],
    session_factory: Annotated[
        async_sessionmaker[AsyncSession], Depends(get_stream_session_factory)
    ],
) -> uuid.UUID:
    """短事务校验 C 端 JWT 并立即释放连接, 防止认证依赖跨越 SSE 流生命周期。"""
    if auth is None or auth.scheme.lower() != "bearer" or not auth.credentials:
        raise UnauthorizedException("未提供有效的 Bearer 访问令牌")
    payload = decode_client_access_token(auth.credentials)
    if await is_jti_revoked(payload.jti):
        raise UnauthorizedException("访问令牌已吊销")
    async with session_factory() as db:
        stmt = select(User.id, User.status, User.token_version).where(User.id == payload.sub)
        row = (await db.execute(stmt)).one_or_none()
    if row is None or row[1] != "active" or row[2] != payload.tv:
        raise UnauthorizedException("用户不存在或登录态已失效")
    return payload.sub


@router.get("/sessions/activity", response_model=ApiResponse[ChatSessionActivityData])
async def get_chat_session_activity(
    request: Request,
    current_user: CurrentUserDep,
    db: DbDep,
) -> ApiResponse[ChatSessionActivityData]:
    """查询当前用户近 7 日对话活跃柱状图、会话统计与最近一次续玩会话。"""
    data = await ChatSessionService.get_session_activity(db, current_user.id)
    return ok(data=data, request_id=_request_id(request))


@router.get("/sessions", response_model=ApiResponse[PaginatedData[ChatSessionSummaryData]])
async def list_chat_sessions(
    request: Request,
    current_user: CurrentUserDep,
    db: DbDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    character_id: Annotated[uuid.UUID | None, Query()] = None,
    include_archived: Annotated[bool, Query()] = False,
) -> ApiResponse[PaginatedData[ChatSessionSummaryData]]:
    """分页查询当前用户会话历史列表 (含角色摘要与最近消息时间)。"""
    data = await ChatSessionService.list_sessions(
        db,
        current_user.id,
        page=page,
        page_size=page_size,
        character_id=character_id,
        include_archived=include_archived,
    )
    return ok(data=data, request_id=_request_id(request))


@router.post("/sessions", response_model=ApiResponse[ChatSessionDetailData])
async def create_chat_session(
    request: Request,
    payload: CreateSessionRequest,
    current_user: CurrentUserDep,
    db: DbDep,
) -> ApiResponse[ChatSessionDetailData]:
    """新建角色会话, 自动初始化默认主线分支、38 变量主控台、6-Tab 状态机与可选开场白。"""
    data = await ChatSessionService.create_session(db, current_user.id, payload)
    return ok(data=data, message="会话创建成功", request_id=_request_id(request))


@router.get("/sessions/{session_id}", response_model=ApiResponse[ChatSessionDetailData])
async def get_chat_session(
    request: Request, session_id: uuid.UUID, current_user: CurrentUserDep, db: DbDep
) -> ApiResponse[ChatSessionDetailData]:
    """获取会话完整详情 (含分支列表、主控台与 6-Tab 状态机)。"""
    data = await ChatSessionService.get_session_detail(db, current_user.id, session_id)
    return ok(data=data, request_id=_request_id(request))


@router.patch("/sessions/{session_id}", response_model=ApiResponse[ChatSessionSummaryData])
async def patch_chat_session(
    request: Request,
    session_id: uuid.UUID,
    payload: UpdateSessionRequest,
    current_user: CurrentUserDep,
    db: DbDep,
) -> ApiResponse[ChatSessionSummaryData]:
    """更新会话标题、置顶、归档、选用模型、预设或挂载世界书列表。"""
    data = await ChatSessionService.update_session(db, current_user.id, session_id, payload)
    return ok(data=data, message="会话更新成功", request_id=_request_id(request))


@router.delete("/sessions/{session_id}", response_model=ApiResponse[DeleteResultData])
async def remove_chat_session(
    request: Request, session_id: uuid.UUID, current_user: CurrentUserDep, db: DbDep
) -> ApiResponse[DeleteResultData]:
    """永久删除当前用户拥有的对话会话及其下属记录。"""
    data = await ChatSessionService.delete_session(db, current_user.id, session_id)
    return ok(data=data, message="会话已删除", request_id=_request_id(request))


@router.get("/sessions/{session_id}/messages", response_model=ApiResponse[ChatMessageListData])
async def list_chat_messages(
    request: Request,
    session_id: uuid.UUID,
    current_user: CurrentUserDep,
    db: DbDep,
    branch_id: Annotated[uuid.UUID | None, Query()] = None,
) -> ApiResponse[ChatMessageListData]:
    """按当前或指定分支返回有序祖先链消息列表。"""
    data = await ChatSessionService.list_messages(
        db, current_user.id, session_id, branch_id=branch_id
    )
    return ok(data=data, request_id=_request_id(request))


@router.delete(
    "/sessions/{session_id}/messages/{message_id}",
    response_model=ApiResponse[DeleteResultData],
)
async def remove_chat_message(
    request: Request,
    session_id: uuid.UUID,
    message_id: uuid.UUID,
    current_user: CurrentUserDep,
    db: DbDep,
) -> ApiResponse[DeleteResultData]:
    """软删除指定消息并在命中分支 head 时自动回退指针。"""
    data = await ChatSessionService.delete_message(db, current_user.id, session_id, message_id)
    return ok(data=data, message="消息已删除", request_id=_request_id(request))


@router.get("/sessions/{session_id}/tree", response_model=ApiResponse[StoryDagData])
async def get_chat_story_tree(
    request: Request, session_id: uuid.UUID, current_user: CurrentUserDep, db: DbDep
) -> ApiResponse[StoryDagData]:
    """返回完整 React Flow DAG 拓扑节点、有向边与分支目录。"""
    data = await get_session_tree(db, current_user.id, session_id)
    return ok(data=data, request_id=_request_id(request))


@router.post("/sessions/{session_id}/branches/fork", response_model=ApiResponse[StoryBranchData])
async def fork_chat_branch(
    request: Request,
    session_id: uuid.UUID,
    payload: ForkBranchRequest,
    current_user: CurrentUserDep,
    db: DbDep,
) -> ApiResponse[StoryBranchData]:
    """基于指定历史消息节点分叉创建新剧情线。"""
    data = await fork_branch(
        db,
        current_user.id,
        session_id,
        payload.from_message_id,
        payload.name,
        switch_to_new=payload.switch_to_new,
    )
    return ok(data=data, message="分支创建成功", request_id=_request_id(request))


@router.post(
    "/sessions/{session_id}/branches/{branch_id}/switch",
    response_model=ApiResponse[StoryBranchData],
)
async def switch_chat_branch(
    request: Request,
    session_id: uuid.UUID,
    branch_id: uuid.UUID,
    current_user: CurrentUserDep,
    db: DbDep,
) -> ApiResponse[StoryBranchData]:
    """切换会话当前活跃剧情分支。"""
    data = await switch_branch(db, current_user.id, session_id, branch_id)
    return ok(data=data, message="分支切换成功", request_id=_request_id(request))


@router.post(
    "/sessions/{session_id}/branches/{branch_id}/truncate",
    response_model=ApiResponse[TruncateBranchData],
)
async def truncate_chat_branch(
    request: Request,
    session_id: uuid.UUID,
    branch_id: uuid.UUID,
    payload: TruncateBranchRequest,
    current_user: CurrentUserDep,
    db: DbDep,
) -> ApiResponse[TruncateBranchData]:
    """回溯截断分支至指定祖先节点并保护跨分支共享祖先。"""
    data = await truncate_branch(
        db, current_user.id, session_id, branch_id, payload.keep_until_message_id
    )
    return ok(data=data, message="分支已回溯截断", request_id=_request_id(request))


@router.patch(
    "/sessions/{session_id}/branches/{branch_id}",
    response_model=ApiResponse[StoryBranchData],
)
async def patch_chat_branch(
    request: Request,
    session_id: uuid.UUID,
    branch_id: uuid.UUID,
    payload: UpdateBranchRequest,
    current_user: CurrentUserDep,
    db: DbDep,
) -> ApiResponse[StoryBranchData]:
    """重命名或归档指定剧情分支 (默认主线不可归档)。"""
    data = await update_branch(
        db, current_user.id, session_id, branch_id, name=payload.name, status=payload.status
    )
    return ok(data=data, message="分支更新成功", request_id=_request_id(request))


@router.get("/sessions/{session_id}/control-panel", response_model=ApiResponse[ControlPanelData])
async def get_chat_control_panel(
    request: Request, session_id: uuid.UUID, current_user: CurrentUserDep, db: DbDep
) -> ApiResponse[ControlPanelData]:
    """获取会话 38 变量主控台配置。"""
    data = await ChatSessionService.get_control_panel(db, current_user.id, session_id)
    return ok(data=data, request_id=_request_id(request))


@router.put("/sessions/{session_id}/control-panel", response_model=ApiResponse[ControlPanelData])
async def put_chat_control_panel(
    request: Request,
    session_id: uuid.UUID,
    payload: ControlPanelUpdateRequest,
    current_user: CurrentUserDep,
    db: DbDep,
) -> ApiResponse[ControlPanelData]:
    """更新会话 38 变量主控台、玩家人设与长期记忆块。"""
    data = await ChatSessionService.update_control_panel(db, current_user.id, session_id, payload)
    return ok(data=data, message="主控台已更新", request_id=_request_id(request))


@router.get(
    "/sessions/{session_id}/narrative-state",
    response_model=ApiResponse[NarrativeStateData],
)
async def get_chat_narrative_state(
    request: Request, session_id: uuid.UUID, current_user: CurrentUserDep, db: DbDep
) -> ApiResponse[NarrativeStateData]:
    """获取会话 6-Tab 纯语义叙事状态机快照。"""
    data = await ChatSessionService.get_narrative_state(db, current_user.id, session_id)
    return ok(data=data, request_id=_request_id(request))


@router.put(
    "/sessions/{session_id}/narrative-state", response_model=ApiResponse[NarrativeStateData]
)
async def put_chat_narrative_state(
    request: Request, session_id: uuid.UUID, payload: NarrativeStateUpdateRequest,
    current_user: CurrentUserDep, db: DbDep,
) -> ApiResponse[NarrativeStateData]:
    """人工更新 6-Tab 叙事状态机 (支持乐观锁版本校验)。"""
    data = await ChatSessionService.update_narrative_state(db, current_user.id, session_id, payload)
    return ok(data=data, message="叙事状态已更新", request_id=_request_id(request))


@router.post("/sessions/{session_id}/stream", response_class=StreamingResponse)
async def stream_chat_reply(
    request: Request, session_id: uuid.UUID, payload: ChatStreamRequest,
    user_id: Annotated[uuid.UUID, Depends(authenticate_stream_user)],
    idempotency_key: Annotated[str, Depends(require_chat_idempotency_key)],
    session_factory: Annotated[
        async_sessionmaker[AsyncSession], Depends(get_stream_session_factory)
    ],
    deps: Annotated[StreamRuntimeDeps, Depends(get_stream_runtime_deps)],
) -> StreamingResponse:
    """三段短事务 SSE 流式对话: Stage 1 预冻结释放连接后进入零 DB 连接推流。"""
    prepared = await prepare_stream_stage1(
        session_factory=session_factory, user_id=user_id, session_id=session_id,
        request=payload, idempotency_key=idempotency_key,
        request_id=_request_id(request), deps=deps,
    )
    return StreamingResponse(
        stream_prepared_chat(session_factory=session_factory, prepared=prepared, deps=deps),
        media_type="text/event-stream; charset=utf-8",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.post("/streams/{stream_id}/stop", response_model=ApiResponse[StopStreamData])
async def stop_chat_stream(
    request: Request, stream_id: str, current_user: CurrentUserDep, db: DbDep
) -> ApiResponse[StopStreamData]:
    """校验归属并向 Redis Abort 频道及本地降级集合写入中止信号。"""
    data = await request_stop_stream(current_user.id, stream_id, db=db)
    return ok(data=data, message="已发送中止信号", request_id=_request_id(request))


__all__ = [
    "authenticate_stream_user",
    "get_stream_runtime_deps",
    "get_stream_session_factory",
    "require_chat_idempotency_key",
    "router",
]
