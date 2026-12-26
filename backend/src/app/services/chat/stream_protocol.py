"""SSE 帧协议编码、Redis/本地 Abort 中止总线、脱库上下文与 LLM 网关绑定。

提供:
- SSE ``event/data`` 帧格式化与 ``Idempotency-Key`` 强校验;
- 跨实例 Redis ``SET`` + ``PUBLISH`` 与进程内降级 Abort 中止信号总线;
- ``StreamPreparedContext`` / ``StreamRuntimeDeps`` 契约与多协议 LLM 网关直接绑定;
- ``LLMStreamChunk`` 分片字段提取与计费辅助函数。

Usage:
    from app.services.chat.stream_protocol import (
        StreamPreparedContext,
        StreamRuntimeDeps,
        build_default_stream_deps,
        format_sse_event,
        request_stop_stream,
    )
"""

from __future__ import annotations

import json
import logging
import math
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final, Literal, Protocol, cast

from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestException, ForbiddenException, NotFoundException
from app.core.redis import get_redis_client
from app.models.chat import ChatMessage, ChatSession
from app.models.llm import LLMModel
from app.schemas.chat import CurrencyType, StopStreamData
from app.schemas.llm import LLMMessage, LLMMessageRole, ResolvedLLMTarget
from app.services.chat.pipeline_runtime import (
    PipelineDependencies,
    PromptMessage,
    build_default_pipeline_dependencies,
)
from app.services.llm.gateway import (
    calculate_actual_cost,
    resolve_llm_target,
    stream_llm_completion,
)

logger = logging.getLogger(__name__)

HEARTBEAT_INTERVAL_SECONDS: Final[float] = 15.0
ABORT_KEY_PREFIX: Final[str] = "chat:stop:"
ABORT_CHANNEL_PREFIX: Final[str] = "chat:abort:"
_ABORT_TTL_SECONDS: Final[int] = 300
_MIN_CHAT_IDEM_LEN: Final[int] = 8
_MAX_CHAT_IDEM_LEN: Final[int] = 96

_local_aborted_runs: set[str] = set()
_active_run_owners: dict[str, uuid.UUID] = {}


class LLMTargetResolver(Protocol):
    """模型路由解析协议 (对齐 ``app.services.llm.gateway.resolve_llm_target``)。"""

    async def __call__(
        self,
        db: AsyncSession,
        model_id: uuid.UUID | None = None,
        *,
        require_public: bool = True,
    ) -> Any: ...


class LLMStreamer(Protocol):
    """多协议 LLM 流式调用协议 (对齐 ``app.services.llm.gateway.stream_llm_completion``)。"""

    def __call__(
        self,
        target: Any,
        messages: Sequence[Any],
        *,
        sampling_params: Mapping[str, Any] | None = None,
        abort_check: Callable[[], Awaitable[bool]] | None = None,
    ) -> AsyncIterator[Any]: ...


class ActualCostCalculator(Protocol):
    """按实耗 Token 计算结算费用协议 (对齐 ``gateway.calculate_actual_cost``)。"""

    def __call__(
        self,
        target: Any,
        *,
        prompt_tokens: int,
        completion_tokens: int,
    ) -> int: ...


@dataclass(frozen=True)
class StreamRuntimeDeps:
    """流式编排器依赖注入容器 (支持生产直接装配与单元测试纯内存隔离)。"""

    resolve_llm_target: LLMTargetResolver
    stream_llm_completion: LLMStreamer
    calculate_actual_cost: ActualCostCalculator
    pipeline_deps: PipelineDependencies = field(
        default_factory=build_default_pipeline_dependencies
    )


@dataclass(frozen=True)
class StreamPreparedContext:
    """Stage 1 事务提交后脱库的纯内存流式执行上下文 (严禁持有任何 ORM 实例)。"""

    run_id: str
    request_id: str
    idempotency_key: str
    user_id: uuid.UUID
    session_id: uuid.UUID
    character_id: uuid.UUID
    branch_id: uuid.UUID
    parent_message_id: uuid.UUID | None
    user_message_id: uuid.UUID
    assistant_message_id: uuid.UUID
    model_id: uuid.UUID
    model_key: str
    currency: CurrencyType
    frozen_amount: int
    freeze_tx_id: uuid.UUID | None
    llm_target: Any
    messages: tuple[PromptMessage, ...]
    sampling_params: dict[str, Any]
    hit_worldbook_ids: tuple[str, ...]
    output_regex_scripts: tuple[dict[str, Any], ...]
    text_replacements: tuple[dict[str, Any], ...]
    context_trace: dict[str, Any]


def format_sse_event(event: str, data: Mapping[str, Any]) -> str:
    """按标准 SSE ``event/data`` 双换行协议编码单帧文本。"""
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {payload}\n\n"


def validate_chat_idempotency_key(raw_key: str | None) -> str:
    """强校验流式对话 ``Idempotency-Key`` (为派生结算/退款后缀预留长度余量)。"""
    if raw_key is None:
        raise BadRequestException("发起流式对话必须携带 Idempotency-Key 请求头")
    cleaned = raw_key.strip()
    if len(cleaned) < _MIN_CHAT_IDEM_LEN or len(cleaned) > _MAX_CHAT_IDEM_LEN:
        raise BadRequestException(
            f"Idempotency-Key 长度必须在 {_MIN_CHAT_IDEM_LEN} 至 {_MAX_CHAT_IDEM_LEN} 字符之间"
        )
    if not cleaned.isascii() or not cleaned.isprintable():
        raise BadRequestException("Idempotency-Key 仅允许可见 ASCII 字符")
    return cleaned


def register_active_run_owner(run_id: str, user_id: uuid.UUID) -> None:
    """登记当前进程活跃流式任务的归属用户, 供快速中止鉴权使用。"""
    if run_id:
        _active_run_owners[run_id] = user_id


def mark_stream_aborted(run_id: str) -> None:
    """在本地进程降级集合中登记流式中止信号。"""
    if run_id:
        _local_aborted_runs.add(run_id)


def clear_stream_abort(run_id: str) -> None:
    """清理本地进程中止标记与活跃归属缓存。"""
    _local_aborted_runs.discard(run_id)
    _active_run_owners.pop(run_id, None)


def clear_all_stream_states() -> None:
    """清空全部进程内流状态缓存 (供单元测试隔离使用)。"""
    _local_aborted_runs.clear()
    _active_run_owners.clear()


async def is_stream_aborted(run_id: str) -> bool:
    """检查本地集合或 Redis ``chat:stop:{run_id}`` 是否存在中止信号。"""
    if not run_id:
        return False
    if run_id in _local_aborted_runs:
        return True
    try:
        client = get_redis_client()
        if bool(await client.exists(f"{ABORT_KEY_PREFIX}{run_id}")):
            _local_aborted_runs.add(run_id)
            return True
    except (RedisError, OSError, TimeoutError) as exc:
        logger.debug("Redis Abort 状态探测降级至本地集合: run_id=%s err=%s", run_id, exc)
    return False


async def request_stop_stream(
    user_id: uuid.UUID,
    run_id: str,
    *,
    db: AsyncSession | None = None,
) -> StopStreamData:
    """校验流归属并广播中止信号至 Redis (``SET`` + ``PUBLISH``) 与本地集合。"""
    cleaned_id = run_id.strip()
    if not cleaned_id:
        raise BadRequestException("stream_id 不能为空")

    local_owner = _active_run_owners.get(cleaned_id)
    if local_owner is not None:
        if local_owner != user_id:
            raise ForbiddenException("无权中止他人的流式对话")
    elif db is not None:
        stmt = (
            select(ChatSession.user_id)
            .join(ChatMessage, ChatMessage.session_id == ChatSession.id)
            .where(ChatMessage.run_id == cleaned_id)
            .limit(1)
        )
        owner_id = (await db.execute(stmt)).scalar_one_or_none()
        if owner_id is None:
            raise NotFoundException("目标流式执行记录不存在", details={"stream_id": cleaned_id})
        if owner_id != user_id:
            raise ForbiddenException("无权中止他人的流式对话")

    mark_stream_aborted(cleaned_id)
    channel = f"{ABORT_CHANNEL_PREFIX}{cleaned_id}"
    try:
        client = get_redis_client()
        await client.set(f"{ABORT_KEY_PREFIX}{cleaned_id}", "1", ex=_ABORT_TTL_SECONDS)
        await client.publish(channel, "1")
    except (RedisError, OSError, TimeoutError) as exc:
        logger.warning(
            "Redis Abort 信号写入失败, 已落入本地降级集合: run_id=%s err=%s",
            cleaned_id,
            exc,
        )
    return StopStreamData(stream_id=cleaned_id, aborted=True, signal_channel=channel)


def _fallback_calculate_cost(
    target: Any,
    *,
    prompt_tokens: int,
    completion_tokens: int,
) -> int:
    """对非 ``ResolvedLLMTarget`` 测试替身按千 Token 单价向上取整计算费用。"""
    in_price = int(getattr(target, "input_price_per_1k", 0) or 0)
    out_price = int(getattr(target, "output_price_per_1k", 0) or 0)
    if prompt_tokens <= 0 and completion_tokens <= 0:
        return 0
    in_cost = math.ceil((prompt_tokens * in_price) / 1000) if prompt_tokens > 0 else 0
    out_cost = math.ceil((completion_tokens * out_price) / 1000) if completion_tokens > 0 else 0
    return max(0, in_cost + out_cost)


def _to_llm_message(msg: Any) -> LLMMessage:
    """将管线 ``PromptMessage`` 或字典转换为强类型 ``LLMMessage``。"""
    if isinstance(msg, LLMMessage):
        return msg
    raw_role = str(getattr(msg, "role", "user"))
    role: LLMMessageRole = (
        cast(LLMMessageRole, raw_role)
        if raw_role in ("system", "user", "assistant")
        else "user"
    )
    content = str(getattr(msg, "content", ""))
    return LLMMessage(role=role, content=content)


def build_default_stream_deps() -> StreamRuntimeDeps:
    """构造默认运行时流式编排依赖, 直接绑定多协议 LLM 网关与叙事管线。"""

    async def _default_resolve(
        db: AsyncSession,
        model_id: uuid.UUID | None = None,
        *,
        require_public: bool = True,
    ) -> ResolvedLLMTarget:
        return await resolve_llm_target(db, model_id=model_id, require_public=require_public)

    async def _default_stream(
        target: Any,
        messages: Sequence[Any],
        *,
        sampling_params: Mapping[str, Any] | None = None,
        abort_check: Callable[[], Awaitable[bool]] | None = None,
    ) -> AsyncIterator[Any]:
        converted = [_to_llm_message(item) for item in messages]
        resolved_target = cast(ResolvedLLMTarget, target)
        async for chunk in stream_llm_completion(
            resolved_target,
            converted,
            sampling_params=dict(sampling_params or {}),
            abort_check=abort_check,
        ):
            yield chunk

    def _default_cost(
        target: Any,
        *,
        prompt_tokens: int,
        completion_tokens: int,
    ) -> int:
        if isinstance(target, ResolvedLLMTarget):
            return calculate_actual_cost(
                target,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            )
        return _fallback_calculate_cost(
            target,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

    return StreamRuntimeDeps(
        resolve_llm_target=_default_resolve,
        stream_llm_completion=_default_stream,
        calculate_actual_cost=_default_cost,
        pipeline_deps=build_default_pipeline_dependencies(),
    )


def extract_currency(raw: Any) -> CurrencyType:
    """规整目标模型币种为 ``star`` 或 ``moon``。"""
    val = str(raw or "star")
    if val not in ("star", "moon"):
        raise BadRequestException("模型计费币种非法", details={"currency": val})
    return cast(Literal["star", "moon"], val)


def extract_target_model_id(target: Any) -> uuid.UUID:
    """从 ``ResolvedLLMTarget`` 或 ``LLMModel`` 提取模型 UUID。"""
    raw = getattr(target, "model_id", None) or getattr(target, "id", None)
    if isinstance(raw, uuid.UUID):
        return raw
    if isinstance(raw, str) and raw:
        return uuid.UUID(raw)
    if isinstance(target, LLMModel):
        return target.id
    return uuid.UUID(int=0)


def extract_chunk_fields(chunk: Any) -> tuple[str, str, str | None, int, int]:
    """从 ``LLMStreamChunk`` 提取 ``(delta, thinking, finish_reason, in_tok, out_tok)``。"""
    delta = str(
        getattr(chunk, "delta_text", None)
        or getattr(chunk, "delta", None)
        or getattr(chunk, "content", None)
        or getattr(chunk, "text", None)
        or ""
    )
    thinking = str(
        getattr(chunk, "delta_thinking", None)
        or getattr(chunk, "thinking", None)
        or getattr(chunk, "thinking_delta", None)
        or getattr(chunk, "reasoning_delta", None)
        or ""
    )
    raw_finish = getattr(chunk, "finish_reason", None)
    finish_reason = str(raw_finish) if raw_finish else None
    usage = getattr(chunk, "usage", None)
    in_tok = int(
        getattr(chunk, "prompt_tokens", 0)
        or getattr(chunk, "input_tokens", 0)
        or (getattr(usage, "prompt_tokens", 0) if usage is not None else 0)
        or (usage.get("prompt_tokens", 0) if isinstance(usage, Mapping) else 0)
        or 0
    )
    out_tok = int(
        getattr(chunk, "completion_tokens", 0)
        or getattr(chunk, "output_tokens", 0)
        or (getattr(usage, "completion_tokens", 0) if usage is not None else 0)
        or (usage.get("completion_tokens", 0) if isinstance(usage, Mapping) else 0)
        or 0
    )
    return delta, thinking, finish_reason, in_tok, out_tok


def resolve_effective_tokens(
    messages: Sequence[PromptMessage],
    *,
    final_content: str,
    final_thinking: str,
    prompt_tokens: int,
    completion_tokens: int,
) -> tuple[int, int]:
    """上游未回传 Token 统计时按字符近似补齐输入与输出 Token 计数。"""
    resolved_in = prompt_tokens
    resolved_out = completion_tokens
    if resolved_in <= 0:
        resolved_in = max(1, sum(len(m.content) for m in messages) // 3)
    if resolved_out <= 0 and (final_content or final_thinking):
        resolved_out = max(1, (len(final_content) + len(final_thinking)) // 3)
    return resolved_in, resolved_out


def build_meta_event(prepared: StreamPreparedContext) -> str:
    """构造 Stage 2 首帧 ``meta`` SSE 文本。"""
    parent_id = (
        str(prepared.parent_message_id) if prepared.parent_message_id is not None else None
    )
    return format_sse_event(
        "meta",
        {
            "stream_id": prepared.run_id,
            "session_id": str(prepared.session_id),
            "user_message_id": str(prepared.user_message_id),
            "assistant_message_id": str(prepared.assistant_message_id),
            "parent_id": parent_id,
            "hit_worldbook_ids": list(prepared.hit_worldbook_ids),
            "model_id": str(prepared.model_id),
        },
    )


def compute_charged_amount(
    prepared: StreamPreparedContext,
    runtime_deps: StreamRuntimeDeps,
    *,
    finish_reason: str,
    final_content: str,
    final_thinking: str,
    prompt_tokens: int,
    completion_tokens: int,
) -> int:
    """按实耗 Token 计算封顶结算金额 (空输出中止记 0 费用)。"""
    if prepared.frozen_amount <= 0:
        return 0
    if finish_reason == "aborted" and not final_content.strip() and not final_thinking.strip():
        return 0
    raw_cost = runtime_deps.calculate_actual_cost(
        prepared.llm_target,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )
    return min(max(0, raw_cost), prepared.frozen_amount)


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
    "build_meta_event",
    "clear_all_stream_states",
    "clear_stream_abort",
    "compute_charged_amount",
    "extract_chunk_fields",
    "extract_currency",
    "extract_target_model_id",
    "format_sse_event",
    "is_stream_aborted",
    "mark_stream_aborted",
    "register_active_run_owner",
    "request_stop_stream",
    "resolve_effective_tokens",
    "validate_chat_idempotency_key",
]
