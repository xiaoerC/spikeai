"""多协议统一 LLM 网关入口: 模型目标解析、SSRF 安全流式调用与实耗计费封顶结算。

设计约束:
1. ``resolve_llm_target`` 在 Stage 1 短事务中加载 ``LLMModel`` + ``LLMProvider`` 并解密密文,
   输出纯内存 ``ResolvedLLMTarget`` 快照, 确保 Stage 2 流式阶段零数据库连接占用。
2. ``stream_llm_completion`` 在任何外呼前强制校验 ``validate_outbound_url_async``,
   联动 ``ThinkStreamParser`` 分离思考链并向 ``metrics_tracker`` 上报 TTFT/成功率/截断率。
3. ``calculate_actual_cost`` 按单价向上取整结算并严格封顶 ``<= target.cost_per_turn``。

Usage:
    from app.services.llm.gateway import (
        LLMMessage,
        LLMStreamChunk,
        ResolvedLLMTarget,
        calculate_actual_cost,
        resolve_llm_target,
        stream_llm_completion,
    )
"""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from typing import Any, Literal, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.crypto import decrypt_secret
from app.core.errors import NotFoundException, ServiceUnavailableException
from app.core.network_guard import validate_outbound_url_async
from app.models.llm import LLMModel, LLMProvider
from app.schemas.llm import (
    LLMMessage,
    LLMStreamChunk,
    ModelCurrency,
    ProviderType,
    ResolvedLLMTarget,
)
from app.services.llm.clients import stream_provider_chunks
from app.services.llm.metrics_tracker import record_model_metrics
from app.services.llm.think_parser import ThinkStreamParser

_VALID_PROVIDER_TYPES = frozenset({"openai", "anthropic", "gemini", "ollama"})
_VALID_CURRENCIES = frozenset({"star", "moon"})


async def resolve_llm_target(
    db: AsyncSession,
    model_id: uuid.UUID | None = None,
    *,
    require_public: bool = True,
) -> ResolvedLLMTarget:
    """查询激活模型与渠道, 解密 API Key 并返回无 DB 依赖的纯内存目标快照。"""
    stmt = (
        select(LLMModel)
        .join(LLMProvider, LLMModel.provider_id == LLMProvider.id)
        .options(joinedload(LLMModel.provider))
        .where(
            LLMModel.is_enabled.is_(True),
            LLMProvider.is_active.is_(True),
        )
    )
    if require_public:
        stmt = stmt.where(LLMModel.is_public.is_(True))

    if model_id is not None:
        stmt = stmt.where(LLMModel.id == model_id)
    else:
        stmt = stmt.order_by(
            LLMModel.sort_order.asc(),
            LLMProvider.priority.asc(),
            LLMModel.created_at.asc(),
        ).limit(1)

    model = (await db.execute(stmt)).scalar_one_or_none()
    if model is None or model.provider is None:
        raise NotFoundException(
            "未找到可用的 LLM 模型配置",
            details={"model_id": str(model_id) if model_id is not None else None},
        )

    provider = model.provider
    if provider.provider_type not in _VALID_PROVIDER_TYPES:
        raise ServiceUnavailableException(
            "模型渠道协议类型配置异常",
            details={"provider_id": str(provider.id)},
        )
    if model.currency not in _VALID_CURRENCIES:
        raise ServiceUnavailableException(
            "模型计费币种配置异常",
            details={"model_id": str(model.id)},
        )

    if provider.encrypted_api_key:
        api_key = decrypt_secret(provider.encrypted_api_key)
    elif provider.provider_type == "ollama":
        api_key = ""
    else:
        raise ServiceUnavailableException(
            "模型渠道未配置有效的加密 API Key",
            details={"provider_id": str(provider.id)},
        )

    custom_headers = {
        str(k): str(v)
        for k, v in (provider.custom_headers_json or {}).items()
        if k is not None and v is not None
    }

    return ResolvedLLMTarget(
        provider_id=provider.id,
        provider_name=provider.name,
        provider_type=cast(ProviderType, provider.provider_type),
        base_url=provider.base_url,
        api_key=api_key,
        custom_headers=custom_headers,
        timeout_seconds=provider.timeout_seconds,
        allow_local_ollama=provider.allow_local_ollama,
        model_id=model.id,
        model_key=model.model_key,
        display_name=model.display_name,
        currency=cast(ModelCurrency, model.currency),
        cost_per_turn=model.cost_per_turn,
        input_price_per_1k=model.input_price_per_1k,
        output_price_per_1k=model.output_price_per_1k,
        context_window=model.context_window,
        max_output_tokens=model.max_output_tokens,
        supports_reasoning=model.supports_reasoning,
    )


async def stream_llm_completion(
    target: ResolvedLLMTarget,
    messages: Sequence[LLMMessage],
    *,
    sampling_params: dict[str, Any] | None = None,
    abort_check: Callable[[], Awaitable[bool]] | None = None,
) -> AsyncIterator[LLMStreamChunk]:
    """在无 DB 连接态执行 SSRF 校验、多协议流式生成、思考链分离与运行指标上报。"""
    safe_base_url = await validate_outbound_url_async(
        target.base_url,
        allow_local_ollama=target.allow_local_ollama,
    )
    effective_target = (
        target
        if safe_base_url == target.base_url
        else target.model_copy(update={"base_url": safe_base_url})
    )

    if abort_check is not None and await abort_check():
        yield LLMStreamChunk(finish_reason="aborted")
        return

    parser = ThinkStreamParser()
    started_at = time.perf_counter()
    ttft_ms: int | None = None
    last_finish_reason: str | None = None
    aborted = False
    succeeded = False

    try:
        async for raw_chunk in stream_provider_chunks(
            effective_target,
            messages,
            sampling_params=sampling_params,
            abort_check=abort_check,
        ):
            visible_delta, parsed_thinking = parser.feed(raw_chunk.delta_text)
            combined_thinking = raw_chunk.delta_thinking + parsed_thinking

            if raw_chunk.finish_reason == "aborted":
                aborted = True
                flushed_visible, flushed_thinking = parser.flush()
                visible_delta += flushed_visible
                combined_thinking += flushed_thinking
                yield LLMStreamChunk(
                    delta_text=visible_delta,
                    delta_thinking=combined_thinking,
                    finish_reason="aborted",
                    prompt_tokens=raw_chunk.prompt_tokens,
                    completion_tokens=raw_chunk.completion_tokens,
                )
                return

            if raw_chunk.finish_reason is not None:
                last_finish_reason = raw_chunk.finish_reason
                flushed_visible, flushed_thinking = parser.flush()
                visible_delta += flushed_visible
                combined_thinking += flushed_thinking

            if ttft_ms is None and (visible_delta or combined_thinking):
                ttft_ms = int((time.perf_counter() - started_at) * 1000)

            if (
                visible_delta
                or combined_thinking
                or raw_chunk.finish_reason is not None
                or raw_chunk.prompt_tokens is not None
                or raw_chunk.completion_tokens is not None
            ):
                yield LLMStreamChunk(
                    delta_text=visible_delta,
                    delta_thinking=combined_thinking,
                    finish_reason=raw_chunk.finish_reason,
                    prompt_tokens=raw_chunk.prompt_tokens,
                    completion_tokens=raw_chunk.completion_tokens,
                )

        flushed_visible, flushed_thinking = parser.flush()
        if flushed_visible or flushed_thinking:
            if ttft_ms is None:
                ttft_ms = int((time.perf_counter() - started_at) * 1000)
            yield LLMStreamChunk(
                delta_text=flushed_visible,
                delta_thinking=flushed_thinking,
            )
        succeeded = True
    finally:
        total_ms = int((time.perf_counter() - started_at) * 1000)
        await record_model_metrics(
            effective_target.model_id,
            ttft_ms=ttft_ms,
            total_ms=total_ms,
            success=(succeeded or aborted),
            truncated=(last_finish_reason == "length"),
        )


def calculate_actual_cost(
    target: ResolvedLLMTarget,
    *,
    prompt_tokens: int,
    completion_tokens: int,
) -> int:
    """按输入/输出千 Token 单价向上取整计算实耗费用, 严格封顶 ``<= target.cost_per_turn``。"""
    if target.cost_per_turn <= 0:
        return 0

    safe_prompt = max(0, int(prompt_tokens))
    safe_completion = max(0, int(completion_tokens))
    if safe_prompt == 0 and safe_completion == 0:
        return 0

    raw_thousandths = (
        safe_prompt * target.input_price_per_1k + safe_completion * target.output_price_per_1k
    )
    estimated = (raw_thousandths + 999) // 1000
    if safe_completion > 0 and estimated < 1:
        estimated = 1
    return min(estimated, target.cost_per_turn)


_ROLE_LITERAL_CHECK: Literal["system", "user", "assistant"] = "user"

__all__ = [
    "LLMMessage",
    "LLMStreamChunk",
    "ResolvedLLMTarget",
    "calculate_actual_cost",
    "resolve_llm_target",
    "stream_llm_completion",
]
