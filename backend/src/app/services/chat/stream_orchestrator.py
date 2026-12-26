"""三段短事务 SSE 流式对话编排引擎。

严格执行零长事务约束:
- Stage 1 (短事务): 鉴权归属、强校验 ``Idempotency-Key``、解析模型、预冻结钱包、落盘占位消息、
  执行 6 步叙事管线并将全部状态脱库为 ``StreamPreparedContext`` 后立即提交释放连接;
- Stage 2 (零 DB 连接): 推送 ``meta`` / ``thinking`` / ``delta`` / ``heartbeat`` SSE 帧,
  实时经 ``NarrativeDeltaFilter`` 剥离隐藏增量块并监听 Redis/本地 Abort 信号;
- Stage 3 (全新短事务): 委托 ``stream_settlement`` 执行落盘、状态机同步与退差或全额退款。

Usage:
    from app.services.chat.stream_orchestrator import (
        orchestrate_chat_stream,
        prepare_stream_stage1,
        request_stop_stream,
        stream_prepared_chat,
    )
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
import uuid
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from app.core.errors import (
    AppException,
    BadRequestException,
    ForbiddenException,
    NotFoundException,
)
from app.models.character import Character
from app.models.chat import ChatMessage, ChatSession, StoryBranch
from app.models.tavern import TavernPreset
from app.schemas.chat import ChatStreamRequest
from app.services.chat.narrative_engine import NarrativeDeltaFilter
from app.services.chat.prompt_pipeline import (
    PipelineContext,
    apply_output_post_processing,
    run_prompt_pipeline,
)
from app.services.chat.stream_protocol import (
    ABORT_CHANNEL_PREFIX,
    ABORT_KEY_PREFIX,
    HEARTBEAT_INTERVAL_SECONDS,
    ActualCostCalculator,
    LLMStreamer,
    LLMTargetResolver,
    StreamPreparedContext,
    StreamRuntimeDeps,
    build_default_stream_deps,
    build_meta_event,
    clear_all_stream_states,
    clear_stream_abort,
    compute_charged_amount,
    extract_chunk_fields,
    extract_currency,
    extract_target_model_id,
    format_sse_event,
    is_stream_aborted,
    mark_stream_aborted,
    register_active_run_owner,
    request_stop_stream,
    resolve_effective_tokens,
    validate_chat_idempotency_key,
)
from app.services.chat.stream_settlement import (
    build_stage1_messages,
    refund_stage3_failure,
    settle_stage3_success,
)
from app.services.tree_service import get_branch_ancestor_chain
from app.services.wallet_service import WalletService

logger = logging.getLogger(__name__)


async def _next_chunk(iterator: AsyncIterator[Any]) -> Any:
    """将异步迭代器单步拉取包装为协程以供 ``asyncio.create_task`` 调度。"""
    return await iterator.__anext__()


async def _resolve_preset_for_turn(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    preferred_ids: Sequence[uuid.UUID | None],
) -> TavernPreset | None:
    """按 请求覆写 > 会话绑定 > 模型默认 > 系统默认 顺序解析有效酒馆预设。"""
    for cand_id in preferred_ids:
        if cand_id is None:
            continue
        stmt = select(TavernPreset).where(
            TavernPreset.id == cand_id,
            TavernPreset.is_active.is_(True),
        )
        preset = (await db.execute(stmt)).scalar_one_or_none()
        if preset is None:
            continue
        if preset.scope == "system" or preset.owner_user_id == user_id:
            return preset
    default_stmt = (
        select(TavernPreset)
        .where(
            TavernPreset.scope == "system",
            TavernPreset.is_default.is_(True),
            TavernPreset.is_active.is_(True),
        )
        .limit(1)
    )
    return (await db.execute(default_stmt)).scalar_one_or_none()


async def _load_stage1_entities(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    request: ChatStreamRequest,
) -> tuple[ChatSession, StoryBranch, uuid.UUID | None, Character]:
    """在 Stage 1 短事务内校验会话归属、活跃分支、父节点与角色卡可用性。"""
    sess_stmt = (
        select(ChatSession)
        .options(
            selectinload(ChatSession.branches),
            selectinload(ChatSession.control_panel),
            selectinload(ChatSession.narrative_state),
        )
        .where(ChatSession.id == session_id)
    )
    session = (await db.execute(sess_stmt)).scalar_one_or_none()
    if session is None:
        raise NotFoundException("对话会话不存在", details={"session_id": str(session_id)})
    if session.user_id != user_id:
        raise ForbiddenException("无权访问该对话会话")

    target_branch_id = request.branch_id or session.active_branch_id
    branch = next((b for b in session.branches if b.id == target_branch_id), None)
    if branch is None and session.branches:
        branch = next((b for b in session.branches if b.is_default), session.branches[0])
    if branch is None:
        raise NotFoundException("会话缺少有效剧情分支")
    if branch.status != "active":
        raise BadRequestException("已归档分支无法继续对话")

    parent_msg_id = request.parent_message_id
    if parent_msg_id is not None:
        p_stmt = select(ChatMessage.id).where(
            ChatMessage.id == parent_msg_id,
            ChatMessage.session_id == session.id,
            ChatMessage.is_deleted.is_(False),
        )
        if (await db.execute(p_stmt)).scalar_one_or_none() is None:
            raise NotFoundException(
                "指定的父消息节点不存在",
                details={"parent_message_id": str(parent_msg_id)},
            )
    else:
        parent_msg_id = branch.head_message_id

    char_stmt = select(Character).where(Character.id == session.character_id)
    character = (await db.execute(char_stmt)).scalar_one_or_none()
    if character is None or character.status in ("banned", "deleted"):
        raise NotFoundException("关联角色卡不可用")
    return session, branch, parent_msg_id, character


async def prepare_stream_stage1(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    request: ChatStreamRequest,
    idempotency_key: str,
    request_id: str | None = None,
    deps: StreamRuntimeDeps | None = None,
) -> StreamPreparedContext:
    """Stage 1 短事务: 准入校验、冻结余额、落盘占位消息并脱库释放数据库连接。"""
    idem_key = validate_chat_idempotency_key(idempotency_key)
    runtime_deps = deps if deps is not None else build_default_stream_deps()
    run_id = f"run_{uuid.uuid4().hex}"
    req_id = request_id or uuid.uuid4().hex

    async with session_factory() as db, db.begin():
        session, branch, parent_msg_id, character = await _load_stage1_entities(
            db, user_id=user_id, session_id=session_id, request=request
        )
        target = await runtime_deps.resolve_llm_target(
            db,
            model_id=request.model_id or session.model_id,
            require_public=True,
        )
        model_id = extract_target_model_id(target)
        model_key = str(getattr(target, "model_key", "") or "")
        currency = extract_currency(getattr(target, "currency", "star"))
        cost_per_turn = max(0, int(getattr(target, "cost_per_turn", 0) or 0))
        ctx_window = int(getattr(target, "context_window", 32768) or 32768)
        default_preset_id = getattr(target, "default_preset_id", None)

        freeze_tx_id: uuid.UUID | None = None
        if cost_per_turn > 0:
            freeze_tx = await WalletService.freeze_for_chat(
                db,
                user_id,
                currency,
                cost_per_turn,
                idempotency_key=f"chat:{idem_key}",
                run_id=run_id,
            )
            freeze_tx_id = freeze_tx.id

        history = await get_branch_ancestor_chain(db, session.id, parent_msg_id)
        preset = await _resolve_preset_for_turn(
            db,
            user_id=user_id,
            preferred_ids=(request.preset_id, session.preset_id, default_preset_id),
        )
        pipe_ctx = PipelineContext(
            db=db,
            user_id=user_id,
            session=session,
            character=character,
            control_panel=session.control_panel,
            narrative_state=session.narrative_state,
            preset=preset,
            history_messages=history,
            raw_user_input=request.content,
            deps=runtime_deps.pipeline_deps,
            max_context_tokens=ctx_window,
        )
        pipe_result = await run_prompt_pipeline(pipe_ctx)

        user_msg, assistant_msg = build_stage1_messages(
            session_id=session.id,
            branch_id=branch.id,
            parent_message_id=parent_msg_id,
            user_content=request.content,
            model_key=model_key,
            currency=currency,
            run_id=run_id,
            context_trace=pipe_result.context_trace,
            now=datetime.now(UTC),
        )
        db.add(user_msg)
        db.add(assistant_msg)
        await db.flush()

        prepared = StreamPreparedContext(
            run_id=run_id,
            request_id=req_id,
            idempotency_key=idem_key,
            user_id=user_id,
            session_id=session.id,
            character_id=character.id,
            branch_id=branch.id,
            parent_message_id=parent_msg_id,
            user_message_id=user_msg.id,
            assistant_message_id=assistant_msg.id,
            model_id=model_id,
            model_key=model_key,
            currency=currency,
            frozen_amount=cost_per_turn,
            freeze_tx_id=freeze_tx_id,
            llm_target=target,
            messages=pipe_result.messages,
            sampling_params=dict(pipe_result.sampling_params),
            hit_worldbook_ids=pipe_result.hit_worldbook_ids,
            output_regex_scripts=pipe_result.output_regex_scripts,
            text_replacements=pipe_result.text_replacements,
            context_trace=dict(pipe_result.context_trace),
        )

    register_active_run_owner(run_id, user_id)
    return prepared


def _build_error_event(exc: Exception, *, refunded: bool, request_id: str) -> str:
    """构造 Stage 2 异常时的 ``error`` SSE 帧文本。"""
    err_code = exc.error_code.name if isinstance(exc, AppException) else "UPSTREAM_UNAVAILABLE"
    err_msg = (
        exc.message
        if isinstance(exc, AppException)
        else "模型生成服务暂不可用, 已为您原路退回预冻结费用"
    )
    return format_sse_event(
        "error",
        {
            "code": err_code,
            "message": err_msg,
            "refunded": refunded,
            "request_id": request_id,
        },
    )


async def _cleanup_stream_resources(
    next_task: asyncio.Task[Any] | None,
    stream_iter: AsyncIterator[Any] | None,
    run_id: str,
) -> None:
    """回收未完成拉流任务、关闭上游异步迭代器并清理进程内中止态。"""
    if next_task is not None:
        if not next_task.done():
            next_task.cancel()
        with contextlib.suppress(Exception, asyncio.CancelledError):
            await next_task
    if stream_iter is not None:
        aclose = getattr(stream_iter, "aclose", None)
        if callable(aclose):
            with contextlib.suppress(Exception):
                await aclose()
    clear_stream_abort(run_id)


async def stream_prepared_chat(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    prepared: StreamPreparedContext,
    deps: StreamRuntimeDeps | None = None,
    heartbeat_interval: float = HEARTBEAT_INTERVAL_SECONDS,
) -> AsyncIterator[str]:
    """执行 Stage 2 (零 DB 连接纯异步推流) 与 Stage 3 (独立短事务清算/全额退款)。"""
    runtime_deps = deps if deps is not None else build_default_stream_deps()
    delta_filter = NarrativeDeltaFilter()
    visible_parts: list[str] = []
    thinking_parts: list[str] = []
    seq, prompt_tokens, completion_tokens = 0, 0, 0
    finish_reason = "stop"

    stream_iter: AsyncIterator[Any] | None = None
    next_task: asyncio.Task[Any] | None = None

    try:
        yield build_meta_event(prepared)

        async def _abort_probe() -> bool:
            return await is_stream_aborted(prepared.run_id)

        stream_iter = runtime_deps.stream_llm_completion(
            prepared.llm_target,
            prepared.messages,
            sampling_params=prepared.sampling_params,
            abort_check=_abort_probe,
        )

        while True:
            if await is_stream_aborted(prepared.run_id):
                finish_reason = "aborted"
                break
            if next_task is None:
                next_task = asyncio.create_task(_next_chunk(stream_iter))

            done_set, _ = await asyncio.wait({next_task}, timeout=heartbeat_interval)
            if not done_set:
                if await is_stream_aborted(prepared.run_id):
                    finish_reason = "aborted"
                    break
                yield format_sse_event("heartbeat", {"ts": int(time.time())})
                continue

            completed_task, next_task = next_task, None
            try:
                chunk = completed_task.result()
            except StopAsyncIteration:
                break

            raw_delta, raw_thinking, chunk_finish, in_tok, out_tok = extract_chunk_fields(chunk)
            if in_tok > 0:
                prompt_tokens = in_tok
            if out_tok > 0:
                completion_tokens = out_tok
            if chunk_finish:
                finish_reason = chunk_finish
            if raw_thinking:
                thinking_parts.append(raw_thinking)
                yield format_sse_event("thinking", {"delta": raw_thinking})
            if raw_delta:
                safe_delta = delta_filter.feed(raw_delta)
                if safe_delta:
                    visible_parts.append(safe_delta)
                    seq += 1
                    yield format_sse_event("delta", {"delta": safe_delta, "seq": seq})
            if await is_stream_aborted(prepared.run_id):
                finish_reason = "aborted"
                break

        if trailing_visible := delta_filter.finalize():
            visible_parts.append(trailing_visible)
            seq += 1
            yield format_sse_event("delta", {"delta": trailing_visible, "seq": seq})

        final_content = apply_output_post_processing(
            "".join(visible_parts),
            regex_scripts=prepared.output_regex_scripts,
            text_replacements=prepared.text_replacements,
            regex_applier=runtime_deps.pipeline_deps.apply_safe_regex_scripts,
        )
        final_thinking = "".join(thinking_parts)
        prompt_tokens, completion_tokens = resolve_effective_tokens(
            prepared.messages,
            final_content=final_content,
            final_thinking=final_thinking,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
        charged_amount = compute_charged_amount(
            prepared,
            runtime_deps,
            finish_reason=finish_reason,
            final_content=final_content,
            final_thinking=final_thinking,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
        done_payload = await settle_stage3_success(
            session_factory=session_factory,
            prepared=prepared,
            final_content=final_content,
            final_thinking=final_thinking,
            finish_reason=finish_reason,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            charged_amount=charged_amount,
            narrative_deltas=delta_filter.extract_deltas(),
        )
        yield format_sse_event("done", done_payload)

    except asyncio.CancelledError:
        await asyncio.shield(
            refund_stage3_failure(
                session_factory=session_factory,
                prepared=prepared,
                reason=f"客户端断开连接退款 ({prepared.run_id})",
            )
        )
        raise
    except Exception as exc:
        logger.exception("流式对话 Stage 2 异常, 触发 Stage 3 全额解冻: run_id=%s", prepared.run_id)
        refunded = await refund_stage3_failure(
            session_factory=session_factory,
            prepared=prepared,
            reason=f"流式生成异常全额退回 ({prepared.run_id})",
        )
        yield _build_error_event(exc, refunded=refunded, request_id=prepared.request_id)
    finally:
        await _cleanup_stream_resources(next_task, stream_iter, prepared.run_id)


async def orchestrate_chat_stream(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    request: ChatStreamRequest,
    idempotency_key: str,
    request_id: str | None = None,
    deps: StreamRuntimeDeps | None = None,
    heartbeat_interval: float = HEARTBEAT_INTERVAL_SECONDS,
) -> AsyncIterator[str]:
    """端到端三段短事务 SSE 便捷编排入口 (依次运行 Stage 1 -> Stage 2 -> Stage 3)。"""
    prepared = await prepare_stream_stage1(
        session_factory=session_factory,
        user_id=user_id,
        session_id=session_id,
        request=request,
        idempotency_key=idempotency_key,
        request_id=request_id,
        deps=deps,
    )
    async for frame in stream_prepared_chat(
        session_factory=session_factory,
        prepared=prepared,
        deps=deps,
        heartbeat_interval=heartbeat_interval,
    ):
        yield frame


__all__ = [
    "ABORT_CHANNEL_PREFIX",
    "ABORT_KEY_PREFIX",
    "HEARTBEAT_INTERVAL_SECONDS",
    "ActualCostCalculator",
    "LLMStreamer",
    "LLMTargetResolver",
    "StreamPreparedContext",
    "StreamRuntimeDeps",
    "build_default_stream_deps",
    "clear_all_stream_states",
    "clear_stream_abort",
    "format_sse_event",
    "is_stream_aborted",
    "mark_stream_aborted",
    "orchestrate_chat_stream",
    "prepare_stream_stage1",
    "request_stop_stream",
    "stream_prepared_chat",
    "validate_chat_idempotency_key",
]
