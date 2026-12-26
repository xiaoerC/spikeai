"""四协议上游 LLM 流式 HTTP 客户端池与协议解析适配器。

统一维护事件循环级共享 ``httpx.AsyncClient`` 连接池 (自动挂载 SSRF 重定向防绕过钩子),
支持 OpenAI Compatible、Anthropic、Gemini 与 Ollama 四种上游协议流式输出解析。

Usage:
    from app.services.llm.clients import close_shared_http_clients, stream_provider_chunks
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from typing import Any, Final
from weakref import WeakKeyDictionary

import httpx

from app.core.errors import ForbiddenException, UpstreamUnavailableException
from app.core.network_guard import build_safe_redirect_hook
from app.schemas.llm import LLMMessage, LLMStreamChunk, ResolvedLLMTarget

logger = logging.getLogger(__name__)

_ANTHROPIC_VERSION: Final[str] = "2023-06-01"
_MAX_ERROR_SNIPPET_LEN: Final[int] = 512
_FORBIDDEN_CUSTOM_HEADERS: Final[frozenset[str]] = frozenset(
    {"host", "content-length", "transfer-encoding", "connection"}
)

_loop_clients: WeakKeyDictionary[asyncio.AbstractEventLoop, dict[bool, httpx.AsyncClient]] = (
    WeakKeyDictionary()
)


def _create_http_client(*, allow_local_ollama: bool) -> httpx.AsyncClient:
    """构建挂载 SSRF 3xx 重定向防绕过钩子的异步 HTTP 连接池客户端。"""
    return httpx.AsyncClient(
        follow_redirects=True,
        max_redirects=3,
        limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
        event_hooks={
            "response": [build_safe_redirect_hook(allow_local_ollama=allow_local_ollama)]
        },
    )


def get_shared_http_client(*, allow_local_ollama: bool = False) -> httpx.AsyncClient:
    """获取当前事件循环绑定的进程级共享 ``httpx.AsyncClient`` 实例。"""
    loop = asyncio.get_running_loop()
    bucket = _loop_clients.get(loop)
    if bucket is None:
        bucket = {}
        _loop_clients[loop] = bucket

    client = bucket.get(allow_local_ollama)
    if client is None or client.is_closed:
        client = _create_http_client(allow_local_ollama=allow_local_ollama)
        bucket[allow_local_ollama] = client
    return client


async def close_shared_http_clients() -> None:
    """关闭当前事件循环下缓存的全部共享 ``httpx.AsyncClient`` 连接池。"""
    loop = asyncio.get_running_loop()
    bucket = _loop_clients.pop(loop, None)
    if not bucket:
        return
    for client in bucket.values():
        if not client.is_closed:
            await client.aclose()


def _sanitize_custom_headers(custom_headers: Mapping[str, str]) -> dict[str, str]:
    """过滤禁止覆盖的传输层头字段, 保留安全的自定义出站 HTTP 头。"""
    return {
        key.strip(): value.strip()
        for key, value in custom_headers.items()
        if key.strip() and key.strip().lower() not in _FORBIDDEN_CUSTOM_HEADERS
    }


def _non_neg_int(value: object) -> int | None:
    """将整型对象转为非负整数, 非整型或布尔值返回 ``None``。"""
    if isinstance(value, int) and not isinstance(value, bool):
        return max(0, value)
    return None


def _normalize_finish_reason(raw: object) -> str | None:
    """将各厂商不同的结束原因统一归一至标准集合。"""
    if not isinstance(raw, str) or not raw.strip():
        return None
    lowered = raw.strip().lower()
    if lowered in {"length", "max_tokens"}:
        return "length"
    if lowered in {"stop", "end_turn", "stop_sequence"}:
        return "stop"
    if lowered in {"content_filter", "safety", "recitation"}:
        return "content_filter"
    return lowered


def _make_chunk(
    *,
    delta_text: str = "",
    delta_thinking: str = "",
    finish_reason: str | None = None,
    prompt_tokens: int | None = None,
    completion_tokens: int | None = None,
) -> LLMStreamChunk | None:
    """仅在至少含有一项有效增量或元数据时构造 ``LLMStreamChunk``。"""
    if (
        not delta_text
        and not delta_thinking
        and finish_reason is None
        and prompt_tokens is None
        and completion_tokens is None
    ):
        return None
    return LLMStreamChunk(
        delta_text=delta_text,
        delta_thinking=delta_thinking,
        finish_reason=finish_reason,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )


def _bounded_max_tokens(
    target: ResolvedLLMTarget,
    sampling: Mapping[str, Any],
    *,
    default_if_missing: int | None = None,
) -> int | None:
    """计算受 ``target.max_output_tokens`` 封顶保护的 ``max_tokens`` 参数。"""
    raw = sampling.get("max_tokens")
    if isinstance(raw, int) and not isinstance(raw, bool) and raw > 0:
        return min(raw, target.max_output_tokens)
    if default_if_missing is not None:
        return min(default_if_missing, target.max_output_tokens)
    return None


def _copy_mapped_sampling(
    dest: dict[str, Any],
    sampling: Mapping[str, Any],
    key_map: Mapping[str, str],
) -> None:
    """按字段映射表拷贝非空采样参数到协议载荷。"""
    for src_key, dst_key in key_map.items():
        val = sampling.get(src_key)
        if val is not None:
            dest[dst_key] = val


def _build_openai_request(
    target: ResolvedLLMTarget,
    messages: Sequence[LLMMessage],
    sampling: Mapping[str, Any],
) -> tuple[str, dict[str, str], dict[str, Any]]:
    """构造 OpenAI Compatible ``/chat/completions`` 流式请求。"""
    base = target.base_url.rstrip("/")
    url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
    headers = _sanitize_custom_headers(target.custom_headers)
    headers["Content-Type"] = "application/json"
    if target.api_key:
        headers["Authorization"] = f"Bearer {target.api_key}"

    payload: dict[str, Any] = {
        "model": target.model_key,
        "messages": [{"role": item.role, "content": item.content} for item in messages],
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    max_tokens = _bounded_max_tokens(target, sampling)
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    _copy_mapped_sampling(
        payload,
        sampling,
        {
            "temperature": "temperature",
            "top_p": "top_p",
            "presence_penalty": "presence_penalty",
            "frequency_penalty": "frequency_penalty",
            "stop": "stop",
            "seed": "seed",
        },
    )
    return url, headers, payload


def _build_anthropic_request(
    target: ResolvedLLMTarget,
    messages: Sequence[LLMMessage],
    sampling: Mapping[str, Any],
) -> tuple[str, dict[str, str], dict[str, Any]]:
    """构造 Anthropic ``/v1/messages`` 流式请求。"""
    base = target.base_url.rstrip("/")
    if base.endswith("/messages"):
        url = base
    elif base.endswith("/v1"):
        url = f"{base}/messages"
    else:
        url = f"{base}/v1/messages"

    headers = _sanitize_custom_headers(target.custom_headers)
    headers["Content-Type"] = "application/json"
    headers["anthropic-version"] = _ANTHROPIC_VERSION
    if target.api_key:
        headers["x-api-key"] = target.api_key

    system_parts = [item.content for item in messages if item.role == "system" and item.content]
    dialog_msgs = [
        {"role": item.role, "content": item.content}
        for item in messages
        if item.role != "system"
    ] or [{"role": "user", "content": " "}]

    payload: dict[str, Any] = {
        "model": target.model_key,
        "messages": dialog_msgs,
        "max_tokens": _bounded_max_tokens(target, sampling, default_if_missing=4096) or 1024,
        "stream": True,
    }
    if system_parts:
        payload["system"] = "\n\n".join(system_parts)
    _copy_mapped_sampling(
        payload,
        sampling,
        {"temperature": "temperature", "top_p": "top_p", "top_k": "top_k"},
    )
    if isinstance(sampling.get("stop"), list) and sampling["stop"]:
        payload["stop_sequences"] = sampling["stop"]
    return url, headers, payload


def _build_gemini_request(
    target: ResolvedLLMTarget,
    messages: Sequence[LLMMessage],
    sampling: Mapping[str, Any],
) -> tuple[str, dict[str, str], dict[str, Any]]:
    """构造 Google Gemini ``:streamGenerateContent?alt=sse`` 流式请求。"""
    base = target.base_url.rstrip("/")
    prefix = base if base.endswith("/v1beta") else f"{base}/v1beta"
    url = f"{prefix}/models/{target.model_key}:streamGenerateContent?alt=sse"

    headers = _sanitize_custom_headers(target.custom_headers)
    headers["Content-Type"] = "application/json"
    if target.api_key:
        headers["x-goog-api-key"] = target.api_key

    system_parts = [item.content for item in messages if item.role == "system" and item.content]
    contents = [
        {
            "role": "model" if item.role == "assistant" else "user",
            "parts": [{"text": item.content}],
        }
        for item in messages
        if item.role != "system"
    ] or [{"role": "user", "parts": [{"text": " "}]}]

    payload: dict[str, Any] = {"contents": contents}
    if system_parts:
        payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}

    gen_config: dict[str, Any] = {}
    _copy_mapped_sampling(
        gen_config,
        sampling,
        {"temperature": "temperature", "top_p": "topP", "top_k": "topK"},
    )
    max_tokens = _bounded_max_tokens(target, sampling)
    if max_tokens is not None:
        gen_config["maxOutputTokens"] = max_tokens
    if isinstance(sampling.get("stop"), list) and sampling["stop"]:
        gen_config["stopSequences"] = sampling["stop"]
    if gen_config:
        payload["generationConfig"] = gen_config
    return url, headers, payload


def _build_ollama_request(
    target: ResolvedLLMTarget,
    messages: Sequence[LLMMessage],
    sampling: Mapping[str, Any],
) -> tuple[str, dict[str, str], dict[str, Any]]:
    """构造 Ollama ``/api/chat`` NDJSON 流式请求。"""
    base = target.base_url.rstrip("/")
    url = base if base.endswith("/api/chat") else f"{base}/api/chat"
    headers = _sanitize_custom_headers(target.custom_headers)
    headers["Content-Type"] = "application/json"
    if target.api_key:
        headers["Authorization"] = f"Bearer {target.api_key}"

    payload: dict[str, Any] = {
        "model": target.model_key,
        "messages": [{"role": item.role, "content": item.content} for item in messages],
        "stream": True,
    }
    options: dict[str, Any] = {}
    _copy_mapped_sampling(
        options,
        sampling,
        {"temperature": "temperature", "top_p": "top_p", "top_k": "top_k"},
    )
    max_tokens = _bounded_max_tokens(target, sampling)
    if max_tokens is not None:
        options["num_predict"] = max_tokens
    if isinstance(sampling.get("stop"), list) and sampling["stop"]:
        options["stop"] = sampling["stop"]
    if options:
        payload["options"] = options
    return url, headers, payload


def _as_dict(val: object) -> dict[str, Any]:
    """将动态 JSON 字段安全窄化为字典。"""
    return val if isinstance(val, dict) else {}


def _as_list(val: object) -> list[Any]:
    """将动态 JSON 字段安全窄化为列表。"""
    return val if isinstance(val, list) else []


def _parse_openai_data(data_str: str) -> LLMStreamChunk | None:
    """解析单条 OpenAI SSE ``data:`` JSON 载荷。"""
    obj = json.loads(data_str)
    if not isinstance(obj, dict):
        return None
    usage = _as_dict(obj.get("usage"))
    delta_text = ""
    delta_thinking = ""
    finish_reason: str | None = None
    choices = _as_list(obj.get("choices"))
    if choices and isinstance(choices[0], dict):
        first = choices[0]
        delta = _as_dict(first.get("delta"))
        content_val = delta.get("content")
        if isinstance(content_val, str):
            delta_text = content_val
        raw_reason = delta.get("reasoning_content")
        if not isinstance(raw_reason, str):
            raw_reason = delta.get("reasoning")
        if isinstance(raw_reason, str):
            delta_thinking = raw_reason
        finish_reason = _normalize_finish_reason(first.get("finish_reason"))
    return _make_chunk(
        delta_text=delta_text,
        delta_thinking=delta_thinking,
        finish_reason=finish_reason,
        prompt_tokens=_non_neg_int(usage.get("prompt_tokens")),
        completion_tokens=_non_neg_int(usage.get("completion_tokens")),
    )


def _parse_anthropic_data(data_str: str, provider_name: str) -> LLMStreamChunk | None:
    """解析单条 Anthropic Messages SSE ``data:`` JSON 载荷。"""
    obj = json.loads(data_str)
    if not isinstance(obj, dict):
        return None
    event_type = str(obj.get("type") or "")
    if event_type == "error":
        raise UpstreamUnavailableException(
            "上游 Anthropic 渠道返回流式错误",
            details={"provider": provider_name},
        )
    if event_type == "message_start":
        msg = _as_dict(obj.get("message"))
        usage = _as_dict(msg.get("usage"))
        return _make_chunk(prompt_tokens=_non_neg_int(usage.get("input_tokens")))
    if event_type == "content_block_delta":
        delta = _as_dict(obj.get("delta"))
        dtype = str(delta.get("type") or "")
        text_val = delta.get("text")
        if dtype == "text_delta" and isinstance(text_val, str):
            return _make_chunk(delta_text=text_val)
        thinking_val = delta.get("thinking")
        if dtype == "thinking_delta" and isinstance(thinking_val, str):
            return _make_chunk(delta_thinking=thinking_val)
        return None
    if event_type == "message_delta":
        delta = _as_dict(obj.get("delta"))
        usage = _as_dict(obj.get("usage"))
        return _make_chunk(
            finish_reason=_normalize_finish_reason(delta.get("stop_reason")),
            completion_tokens=_non_neg_int(usage.get("output_tokens")),
        )
    return None


def _parse_gemini_data(data_str: str) -> LLMStreamChunk | None:
    """解析单条 Gemini SSE ``data:`` JSON 载荷。"""
    obj = json.loads(data_str)
    if not isinstance(obj, dict):
        return None
    usage = _as_dict(obj.get("usageMetadata"))
    text_parts: list[str] = []
    thinking_parts: list[str] = []
    finish_reason: str | None = None
    candidates = _as_list(obj.get("candidates"))
    if candidates and isinstance(candidates[0], dict):
        first = candidates[0]
        content = _as_dict(first.get("content"))
        parts = _as_list(content.get("parts"))
        for part in parts:
            if not isinstance(part, dict):
                continue
            raw_text = part.get("text")
            if isinstance(raw_text, str) and raw_text:
                (thinking_parts if part.get("thought") is True else text_parts).append(raw_text)
        finish_reason = _normalize_finish_reason(first.get("finishReason"))
    return _make_chunk(
        delta_text="".join(text_parts),
        delta_thinking="".join(thinking_parts),
        finish_reason=finish_reason,
        prompt_tokens=_non_neg_int(usage.get("promptTokenCount")),
        completion_tokens=_non_neg_int(usage.get("candidatesTokenCount")),
    )


def _parse_ollama_line(line: str) -> LLMStreamChunk | None:
    """解析单条 Ollama ``/api/chat`` NDJSON 行。"""
    obj = json.loads(line)
    if not isinstance(obj, dict):
        return None
    msg = _as_dict(obj.get("message"))
    done = bool(obj.get("done", False))
    content_val = msg.get("content")
    thinking_val = msg.get("thinking")
    return _make_chunk(
        delta_text=content_val if isinstance(content_val, str) else "",
        delta_thinking=thinking_val if isinstance(thinking_val, str) else "",
        finish_reason=_normalize_finish_reason(obj.get("done_reason") or "stop") if done else None,
        prompt_tokens=_non_neg_int(obj.get("prompt_eval_count")),
        completion_tokens=_non_neg_int(obj.get("eval_count")),
    )


def _build_protocol_request(
    target: ResolvedLLMTarget,
    messages: Sequence[LLMMessage],
    sampling: Mapping[str, Any],
) -> tuple[str, dict[str, str], dict[str, Any]]:
    """按协议类型分发构造上游请求 URL、Headers 与 JSON Body。"""
    if target.provider_type == "openai":
        return _build_openai_request(target, messages, sampling)
    if target.provider_type == "anthropic":
        return _build_anthropic_request(target, messages, sampling)
    if target.provider_type == "gemini":
        return _build_gemini_request(target, messages, sampling)
    return _build_ollama_request(target, messages, sampling)


def _parse_protocol_line(
    provider_type: str,
    provider_name: str,
    raw_line: str,
) -> tuple[LLMStreamChunk | None, bool]:
    """解析单行 SSE/NDJSON 输出, 返回 ``(chunk, should_stop)``。"""
    stripped = raw_line.strip()
    if not stripped or stripped.startswith(":"):
        return None, False

    if provider_type == "ollama":
        try:
            chunk = _parse_ollama_line(stripped)
        except json.JSONDecodeError:
            logger.warning("忽略非法 Ollama NDJSON 帧: provider=%s", provider_name)
            return None, False
        return chunk, bool(chunk is not None and chunk.finish_reason is not None)

    if not stripped.startswith("data:"):
        return None, False
    data_str = stripped[5:].strip()
    if not data_str:
        return None, False
    if data_str == "[DONE]":
        return None, True

    try:
        if provider_type == "openai":
            return _parse_openai_data(data_str), False
        if provider_type == "anthropic":
            return _parse_anthropic_data(data_str, provider_name), False
        return _parse_gemini_data(data_str), False
    except json.JSONDecodeError:
        logger.warning(
            "忽略非法上游 SSE JSON 帧: provider=%s type=%s",
            provider_name,
            provider_type,
        )
        return None, False


async def stream_provider_chunks(
    target: ResolvedLLMTarget,
    messages: Sequence[LLMMessage],
    *,
    sampling_params: Mapping[str, Any] | None = None,
    abort_check: Callable[[], Awaitable[bool]] | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> AsyncIterator[LLMStreamChunk]:
    """向上游多协议 LLM 渠道发起流式请求并产出标准化 ``LLMStreamChunk``。"""
    url, headers, payload = _build_protocol_request(target, messages, dict(sampling_params or {}))
    client = (
        http_client
        if http_client is not None
        else get_shared_http_client(allow_local_ollama=target.allow_local_ollama)
    )
    timeout = httpx.Timeout(
        connect=min(10.0, float(target.timeout_seconds)),
        read=float(target.timeout_seconds),
        write=15.0,
        pool=10.0,
    )

    try:
        async with client.stream(
            "POST",
            url,
            headers=headers,
            json=payload,
            timeout=timeout,
        ) as response:
            if response.status_code >= 400:
                snippet = (await response.aread()).decode("utf-8", errors="replace")[
                    :_MAX_ERROR_SNIPPET_LEN
                ]
                logger.warning(
                    "上游 LLM 渠道返回错误响应: provider=%s status=%d snippet=%s",
                    target.provider_name,
                    response.status_code,
                    snippet,
                )
                raise UpstreamUnavailableException(
                    f"上游 LLM 渠道请求失败 (HTTP {response.status_code})",
                    details={
                        "provider": target.provider_name,
                        "status_code": response.status_code,
                    },
                )

            async for line in response.aiter_lines():
                if abort_check is not None and await abort_check():
                    yield LLMStreamChunk(finish_reason="aborted")
                    return
                chunk, should_stop = _parse_protocol_line(
                    target.provider_type,
                    target.provider_name,
                    line,
                )
                if chunk is not None:
                    yield chunk
                if should_stop:
                    return
    except (ForbiddenException, UpstreamUnavailableException):
        raise
    except httpx.TimeoutException as exc:
        logger.warning("上游 LLM 渠道流式响应超时: provider=%s err=%s", target.provider_name, exc)
        raise UpstreamUnavailableException(
            "上游 LLM 渠道响应超时, 请稍后重试",
            details={"provider": target.provider_name},
        ) from exc
    except httpx.HTTPError as exc:
        logger.warning("上游 LLM 渠道网络通信异常: provider=%s err=%s", target.provider_name, exc)
        raise UpstreamUnavailableException(
            "上游 LLM 渠道暂不可达, 请稍后重试",
            details={"provider": target.provider_name},
        ) from exc


__all__ = [
    "LLMMessage",
    "LLMStreamChunk",
    "ResolvedLLMTarget",
    "close_shared_http_clients",
    "get_shared_http_client",
    "stream_provider_chunks",
]
