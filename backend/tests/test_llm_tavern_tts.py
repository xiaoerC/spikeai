"""LLM 网关、酒馆管线、防 ReDoS 正则与受控 TTS 单元测试套件 (零外网调用)。

覆盖范围:
- ThinkStreamParser 跨分片/逐字符拆分与流尾 flush
- ModelMetricsTracker 滑动窗口统计与 Redis 故障内存降级
- OpenAI / Anthropic / Gemini / Ollama 四协议流式解析与 Abort 优雅中止
- SSRF 阻断、3xx 重定向拦截与探活改址禁止复用库中密文防线
- calculate_actual_cost 向上取整与封顶保护
- 酒馆单遍防炸弹宏展开、模块化槽位装配、深度注入与 Token 预算裁剪
- regex 灾难性回溯 ReDoS 0.2s 超时熔断
- TTS 鉴权、音色白名单、语速音调校验、限流与 mock 零外网音频合成
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport
from redis.exceptions import ConnectionError as RedisConnectionError

from app.api.v1.llm import router as llm_router
from app.api.v1.tavern import router as tavern_router
from app.api.v1.tts import router as tts_router
from app.core.crypto import encrypt_secret
from app.core.database import get_async_db
from app.core.errors import (
    BadRequestException,
    ErrorCode,
    ForbiddenException,
    UpstreamUnavailableException,
)
from app.core.network_guard import build_safe_redirect_hook
from app.core.rate_limit import clear_memory_buckets
from app.core.security import get_current_user
from app.main import RequestIDMiddleware, _register_exception_handlers
from app.models.llm import LLMModel, LLMProvider
from app.models.tavern import TavernPreset
from app.schemas.llm import (
    LLMMessage,
    ProviderProbeRequest,
    ResolvedLLMTarget,
)
from app.schemas.tavern import TavernPresetUpdateRequest
from app.services import tts_service
from app.services.llm import clients as llm_clients
from app.services.llm import gateway as llm_gateway
from app.services.llm import metrics_tracker as metrics_mod
from app.services.llm import provider_service as provider_mod
from app.services.llm.metrics_tracker import ModelMetricsTracker
from app.services.llm.think_parser import ThinkStreamParser
from app.services.tavern import preset_service as preset_mod
from app.services.tavern.macro_engine import expand_macros
from app.services.tavern.pipeline_assembler import (
    TavernContextInput,
    assemble_tavern_prompt,
)
from app.services.tavern.preset_service import TavernPresetService, build_preset_cache_key
from app.services.tavern.safe_regex import (
    apply_safe_regex_scripts,
    test_safe_regex_script,
)


class _FailingRedis:
    """模拟 Redis 连接不可用, 验证各组件平滑降级路径。"""

    def pipeline(self, *, transaction: bool = False) -> _FailingRedis:
        _ = transaction
        return self

    async def __aenter__(self) -> _FailingRedis:
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    def lpush(self, *_args: object) -> None:
        return None

    def ltrim(self, *_args: object) -> None:
        return None

    def expire(self, *_args: object) -> None:
        return None

    def lrange(self, *_args: object) -> None:
        return None

    def set(self, *_args: object, **_kwargs: object) -> None:
        return None

    async def execute(self) -> list[Any]:
        raise RedisConnectionError("redis offline")

    async def get(self, *_args: object) -> str | None:
        raise RedisConnectionError("redis offline")

    async def delete(self, *_args: object) -> int:
        raise RedisConnectionError("redis offline")

    async def incr(self, *_args: object) -> int:
        raise RedisConnectionError("redis offline")


class _FakeScalarResult:
    """轻量模拟 SQLAlchemy Result 标量读取接口。"""

    def __init__(self, items: list[Any]) -> None:
        self._items = items

    def scalar_one_or_none(self) -> Any:
        return self._items[0] if self._items else None

    def scalars(self) -> _FakeScalarResult:
        return self

    def all(self) -> list[Any]:
        return list(self._items)


class _FakeAsyncDB:
    """无数据库依赖的轻量异步 Session 桩对象。"""

    def __init__(
        self,
        *,
        execute_items: list[Any] | None = None,
        get_map: dict[uuid.UUID, Any] | None = None,
    ) -> None:
        self._execute_items = list(execute_items or [])
        self._get_map = dict(get_map or {})
        self.added: list[Any] = []
        self.deleted: list[Any] = []
        self.committed: bool = False

    async def execute(self, _stmt: Any) -> _FakeScalarResult:
        return _FakeScalarResult(self._execute_items)

    async def get(self, _model_cls: Any, obj_id: uuid.UUID) -> Any:
        return self._get_map.get(obj_id)

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    async def delete(self, obj: Any) -> None:
        self.deleted.append(obj)

    async def commit(self) -> None:
        self.committed = True

    async def refresh(self, _obj: Any) -> None:
        return None


def _build_target(
    *,
    provider_type: str = "openai",
    base_url: str = "https://93.184.216.34/v1",
    api_key: str = "demo-provider-token-alpha",
    allow_local_ollama: bool = False,
    cost_per_turn: int = 10,
    input_price_per_1k: int = 1,
    output_price_per_1k: int = 2,
) -> ResolvedLLMTarget:
    """构造测试用内存态 LLM 目标快照 (使用公网 IP 字面量规避真实 DNS 依赖)。"""
    return ResolvedLLMTarget(
        provider_id=uuid.uuid4(),
        provider_name=f"provider-{provider_type}",
        provider_type=provider_type,  # type: ignore[arg-type]
        base_url=base_url,
        api_key=api_key,
        custom_headers={"X-Custom-Trace": "unit-test"},
        timeout_seconds=15,
        allow_local_ollama=allow_local_ollama,
        model_id=uuid.uuid4(),
        model_key="test-model-v1",
        display_name="Test Model",
        currency="star",
        cost_per_turn=cost_per_turn,
        input_price_per_1k=input_price_per_1k,
        output_price_per_1k=output_price_per_1k,
        context_window=32768,
        max_output_tokens=2048,
        supports_reasoning=True,
    )


def _build_slice_test_app() -> FastAPI:
    """装配挂载 llm / tavern / tts 路由及全局异常信封的独立测试应用。"""
    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)
    _register_exception_handlers(app)
    app.include_router(llm_router, prefix="/api/v1")
    app.include_router(tavern_router, prefix="/api/v1")
    app.include_router(tts_router, prefix="/api/v1")
    return app


def test_think_parser_cross_chunk_and_char_by_char() -> None:
    """验证 <think> 标签跨分片、逐字符切分、大小写混合与普通小于号场景无损解析。"""
    parser = ThinkStreamParser()
    sample = "前置a < b <THI" "NK>第一步思考</th" "ink>正文1<think>第二段</THINK>结尾<t"
    visible_chunks: list[str] = []
    thinking_chunks: list[str] = []

    for ch in sample:
        vis, thk = parser.feed(ch)
        visible_chunks.append(vis)
        thinking_chunks.append(thk)

    tail_vis, tail_thk = parser.flush()
    visible_chunks.append(tail_vis)
    thinking_chunks.append(tail_thk)

    assert "".join(visible_chunks) == "前置a < b 正文1结尾<t"
    assert "".join(thinking_chunks) == "第一步思考第二段"
    assert not parser.in_think


async def test_metrics_tracker_sliding_window_and_memory_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 Redis 故障时平滑降级内存滑动窗口并精确统计 TTFT/成功率/截断率/负载水位。"""
    monkeypatch.setattr(metrics_mod, "get_redis_client", lambda: _FailingRedis())
    tracker = ModelMetricsTracker(window_size=4)
    model_id = uuid.uuid4()

    empty_snap = await tracker.get_metrics(model_id)
    assert empty_snap.sample_count == 0
    assert empty_snap.load_level == "unknown"

    await tracker.record_sample(model_id, ttft_ms=100, total_ms=500, success=True, truncated=False)
    await tracker.record_sample(model_id, ttft_ms=200, total_ms=600, success=True, truncated=False)
    await tracker.record_sample(model_id, ttft_ms=300, total_ms=700, success=True, truncated=True)
    await tracker.record_sample(model_id, ttft_ms=400, total_ms=800, success=True, truncated=False)
    # 写入第 5 条挤出最早一条 (100ms), 窗口仅剩 [200, 300, 400, None(fail)]
    await tracker.record_sample(
        model_id,
        ttft_ms=None,
        total_ms=900,
        success=False,
        truncated=False,
    )

    snap = await tracker.get_metrics(model_id)
    assert snap.sample_count == 4
    assert snap.ttft_ms == 300
    assert snap.success_rate == 0.75
    assert snap.truncation_rate == round(1 / 3, 4)
    assert snap.load_level == "high"


@pytest.mark.parametrize("protocol", ["openai", "anthropic", "gemini", "ollama"])
async def test_stream_llm_completion_four_protocols_mock_transport(
    monkeypatch: pytest.MonkeyPatch,
    protocol: str,
) -> None:
    """验证 OpenAI / Anthropic / Gemini / Ollama 四协议流式解析 (MockTransport 零外网)。"""
    monkeypatch.setattr(metrics_mod, "get_redis_client", lambda: _FailingRedis())
    metrics_mod.clear_memory_metrics()

    captured_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        if protocol == "openai":
            body = (
                'data: {"choices":[{"delta":{"reasoning_content":"先分析"}}]}\n\n'
                'data: {"choices":[{"delta":{"content":"<thi"}}]}\n\n'
                'data: {"choices":[{"delta":{"content":"nk>再推演</think>你好"}}]}\n\n'
                'data: {"choices":[{"delta":{"content":"世界"},"finish_reason":"stop"}],'
                '"usage":{"prompt_tokens":120,"completion_tokens":45}}\n\n'
                "data: [DONE]\n\n"
            )
            return httpx.Response(200, content=body.encode("utf-8"))
        if protocol == "anthropic":
            thinking_ev = (
                '{"type":"content_block_delta",'
                '"delta":{"type":"thinking_delta","thinking":"思路"}}'
            )
            text_ev = (
                '{"type":"content_block_delta",'
                '"delta":{"type":"text_delta","text":"回复正文"}}'
            )
            delta_ev = (
                '{"type":"message_delta",'
                '"delta":{"stop_reason":"max_tokens"},"usage":{"output_tokens":33}}'
            )
            body = (
                "event: message_start\n"
                'data: {"type":"message_start","message":{"usage":{"input_tokens":88}}}\n\n'
                f"event: content_block_delta\ndata: {thinking_ev}\n\n"
                f"event: content_block_delta\ndata: {text_ev}\n\n"
                f"event: message_delta\ndata: {delta_ev}\n\n"
                "event: message_stop\n"
                'data: {"type":"message_stop"}\n\n'
            )
            return httpx.Response(200, content=body.encode("utf-8"))
        if protocol == "gemini":
            thought_chunk = json.dumps(
                {
                    "candidates": [
                        {"content": {"parts": [{"text": "推理步骤", "thought": True}]}}
                    ]
                },
                ensure_ascii=False,
            )
            answer_chunk = json.dumps(
                {
                    "candidates": [
                        {
                            "content": {"parts": [{"text": "最终回答"}]},
                            "finishReason": "STOP",
                        }
                    ],
                    "usageMetadata": {
                        "promptTokenCount": 60,
                        "candidatesTokenCount": 25,
                    },
                },
                ensure_ascii=False,
            )
            body = f"data: {thought_chunk}\n\ndata: {answer_chunk}\n\n"
            return httpx.Response(200, content=body.encode("utf-8"))

        ndjson = (
            json.dumps({"message": {"thinking": "本地思考", "content": ""}, "done": False})
            + "\n"
            + json.dumps({"message": {"content": "本地回复"}, "done": False})
            + "\n"
            + json.dumps(
                {
                    "message": {"content": ""},
                    "done": True,
                    "done_reason": "stop",
                    "prompt_eval_count": 40,
                    "eval_count": 18,
                }
            )
            + "\n"
        )
        return httpx.Response(200, content=ndjson.encode("utf-8"))

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(
        llm_clients,
        "get_shared_http_client",
        lambda *, allow_local_ollama=False: mock_client,
    )

    is_ollama = protocol == "ollama"
    target = _build_target(
        provider_type=protocol,
        base_url="http://127.0.0.1:11434" if is_ollama else "https://93.184.216.34",
        api_key="" if is_ollama else "demo-api-credential-xyz",
        allow_local_ollama=is_ollama,
    )
    messages = [
        LLMMessage(role="system", content="你是叙梦角色扮演助手"),
        LLMMessage(role="user", content="打个招呼"),
    ]

    chunks = [
        chunk
        async for chunk in llm_gateway.stream_llm_completion(
            target,
            messages,
            sampling_params={"temperature": 0.7, "max_tokens": 512},
        )
    ]
    await mock_client.aclose()

    visible = "".join(c.delta_text for c in chunks)
    thinking = "".join(c.delta_thinking for c in chunks)
    finish_reasons = [c.finish_reason for c in chunks if c.finish_reason is not None]
    prompt_tokens = [c.prompt_tokens for c in chunks if c.prompt_tokens is not None]
    completion_tokens = [c.completion_tokens for c in chunks if c.completion_tokens is not None]

    assert len(captured_requests) == 1
    req = captured_requests[0]
    if protocol == "openai":
        assert visible == "你好世界"
        assert thinking == "先分析再推演"
        assert finish_reasons == ["stop"]
        assert prompt_tokens == [120] and completion_tokens == [45]
        assert req.headers["authorization"] == "Bearer demo-api-credential-xyz"
    elif protocol == "anthropic":
        assert visible == "回复正文"
        assert thinking == "思路"
        assert finish_reasons == ["length"]
        assert prompt_tokens == [88] and completion_tokens == [33]
        assert req.headers["x-api-key"] == "demo-api-credential-xyz"
    elif protocol == "gemini":
        assert visible == "最终回答"
        assert thinking == "推理步骤"
        assert finish_reasons == ["stop"]
        assert prompt_tokens == [60] and completion_tokens == [25]
        assert req.headers["x-goog-api-key"] == "demo-api-credential-xyz"
        assert "key=" not in str(req.url)
    else:
        assert visible == "本地回复"
        assert thinking == "本地思考"
        assert finish_reasons == ["stop"]
        assert prompt_tokens == [40] and completion_tokens == [18]

    recorded = await metrics_mod.get_model_metrics(target.model_id)
    assert recorded.sample_count == 1
    assert recorded.success_rate == 1.0


async def test_stream_llm_completion_abort_check_stops_immediately(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 abort_check 返回 True 时立即关闭上游流并返回 finish_reason='aborted'。"""
    monkeypatch.setattr(metrics_mod, "get_redis_client", lambda: _FailingRedis())

    def handler(_request: httpx.Request) -> httpx.Response:
        body = (
            'data: {"choices":[{"delta":{"content":"第一段"}}]}\n\n'
            'data: {"choices":[{"delta":{"content":"不应输出"}}]}\n\n'
            "data: [DONE]\n\n"
        )
        return httpx.Response(200, content=body.encode("utf-8"))

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(
        llm_clients,
        "get_shared_http_client",
        lambda *, allow_local_ollama=False: mock_client,
    )

    seen_lines = 0

    async def abort_after_first() -> bool:
        nonlocal seen_lines
        seen_lines += 1
        return seen_lines > 2

    target = _build_target(provider_type="openai")
    chunks = [
        c
        async for c in llm_gateway.stream_llm_completion(
            target,
            [LLMMessage(role="user", content="hi")],
            abort_check=abort_after_first,
        )
    ]
    await mock_client.aclose()

    assert chunks[-1].finish_reason == "aborted"
    assert "不应输出" not in "".join(c.delta_text for c in chunks)


async def test_ssrf_and_redirect_and_probe_secret_exfiltration_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 SSRF 私网拦截、3xx 重定向拦截与探活改址禁止复用数据库加密密钥防线。"""
    monkeypatch.setattr(metrics_mod, "get_redis_client", lambda: _FailingRedis())

    # 1. 云元数据地址 SSRF 拦截
    metadata_target = _build_target(base_url="http://169.254.169.254/latest/meta-data")
    with pytest.raises(ForbiddenException):
        async for _ in llm_gateway.stream_llm_completion(
            metadata_target,
            [LLMMessage(role="user", content="test")],
        ):
            pass

    # 2. 3xx 重定向跳转到私网 IP 被 redirect hook 拦截
    def redirect_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            302,
            headers={"Location": "http://127.0.0.1:8080/internal-admin"},
        )

    redirect_client = httpx.AsyncClient(
        transport=httpx.MockTransport(redirect_handler),
        follow_redirects=True,
        event_hooks={"response": [build_safe_redirect_hook(allow_local_ollama=False)]},
    )
    monkeypatch.setattr(
        llm_clients,
        "get_shared_http_client",
        lambda *, allow_local_ollama=False: redirect_client,
    )
    public_target = _build_target(base_url="https://93.184.216.34/v1")
    with pytest.raises(ForbiddenException):
        async for _ in llm_gateway.stream_llm_completion(
            public_target,
            [LLMMessage(role="user", content="test")],
        ):
            pass
    await redirect_client.aclose()

    # 3. 探活修改 base_url 且未传新 api_key 时, 严禁复用库中密文
    stored_provider = LLMProvider(
        id=uuid.uuid4(),
        name="saved-openai",
        provider_type="openai",
        base_url="https://93.184.216.34/v1",
        encrypted_api_key=encrypt_secret("secret-stored-in-db-999"),
        api_key_masked="secr****-999",
        custom_headers_json={},
        timeout_seconds=30,
        allow_local_ollama=False,
        is_active=True,
        priority=100,
    )
    fake_db = _FakeAsyncDB(get_map={stored_provider.id: stored_provider})

    with pytest.raises(ForbiddenException) as exc_info:
        await provider_mod.validate_provider_probe(
            fake_db,  # type: ignore[arg-type]
            ProviderProbeRequest(
                provider_id=stored_provider.id,
                provider_type="openai",
                base_url="https://93.184.216.35/v1",
                api_key=None,
            ),
        )
    assert exc_info.value.status_code == 403

    # 4. 保持原 base_url 不变时允许安全复用库中密文探活
    seen_auth_headers: list[str] = []

    def probe_ok_handler(request: httpx.Request) -> httpx.Response:
        seen_auth_headers.append(request.headers.get("authorization", ""))
        return httpx.Response(200, json={"data": [{"id": "gpt-4o-mini"}]})

    probe_client = httpx.AsyncClient(transport=httpx.MockTransport(probe_ok_handler))
    probe_result = await provider_mod.validate_provider_probe(
        fake_db,  # type: ignore[arg-type]
        ProviderProbeRequest(
            provider_id=stored_provider.id,
            provider_type="openai",
            base_url="https://93.184.216.34/v1/",
            api_key=None,
        ),
        http_client=probe_client,
    )
    await probe_client.aclose()

    assert probe_result.healthy is True
    assert probe_result.discovered_models == ["gpt-4o-mini"]
    assert seen_auth_headers == ["Bearer secret-stored-in-db-999"]


async def test_resolve_llm_target_and_calculate_actual_cost() -> None:
    """验证 resolve_llm_target 密文解密与 calculate_actual_cost 向上取整/封顶策略。"""
    provider = LLMProvider(
        id=uuid.uuid4(),
        name="primary-openai",
        provider_type="openai",
        base_url="https://93.184.216.34/v1",
        encrypted_api_key=encrypt_secret("decrypted-runtime-key"),
        api_key_masked="decr****-key",
        custom_headers_json={"X-Org": "naro"},
        timeout_seconds=45,
        allow_local_ollama=False,
        is_active=True,
        priority=10,
    )
    model = LLMModel(
        id=uuid.uuid4(),
        provider_id=provider.id,
        model_key="naro-pro",
        display_name="Naro Pro",
        tier="pro",
        currency="moon",
        cost_per_turn=10,
        input_price_per_1k=1,
        output_price_per_1k=2,
        context_window=65536,
        max_output_tokens=4096,
        supports_reasoning=True,
        is_enabled=True,
        is_public=True,
        sort_order=1,
    )
    model.provider = provider
    fake_db = _FakeAsyncDB(execute_items=[model])

    target = await llm_gateway.resolve_llm_target(fake_db)  # type: ignore[arg-type]
    assert target.api_key == "decrypted-runtime-key"
    assert target.model_key == "naro-pro"
    assert target.currency == "moon"

    assert llm_gateway.calculate_actual_cost(target, prompt_tokens=0, completion_tokens=0) == 0
    assert llm_gateway.calculate_actual_cost(target, prompt_tokens=500, completion_tokens=100) == 1
    assert llm_gateway.calculate_actual_cost(target, prompt_tokens=1500, completion_tokens=600) == 3
    # 超过 cost_per_turn 必须严格封顶
    assert (
        llm_gateway.calculate_actual_cost(target, prompt_tokens=20000, completion_tokens=10000)
        == 10
    )

    free_target = target.model_copy(update={"cost_per_turn": 0})
    assert (
        llm_gateway.calculate_actual_cost(free_target, prompt_tokens=2000, completion_tokens=1000)
        == 0
    )


def test_tavern_macro_engine_and_prompt_assembler_budget() -> None:
    """验证单遍防宏炸弹展开、槽位编排、深度注入、输入正则与最早历史裁剪。"""
    fixed_now = datetime(2026, 5, 1, 14, 30, tzinfo=UTC)
    rendered = expand_macros(
        "{{char}}对{{user}}说: 好感={{var:affinity}}, 日期={{date}} {{time}}, 未知={{keep}}",
        char_name="林栖",
        user_name="{{char}}",
        variables={"affinity": "{{var:loop}}", "loop": "boom"},
        now=fixed_now,
    )
    # 确认单遍替换: user 替换出的 {{char}} 与 var 替换出的 {{var:loop}} 均不被二次递归展开
    assert rendered == "林栖对{{char}}说: 好感={{var:loop}}, 日期=2026-05-01 14:30, 未知={{keep}}"

    preset = TavernPreset(
        id=uuid.uuid4(),
        scope="system",
        owner_user_id=None,
        name="标准叙事预设",
        description="系统默认",
        is_default=True,
        is_active=True,
        prompts_json=[
            {"identifier": "main", "role": "system", "content": "扮演 {{char}}, 面向 {{user}}"},
            {"identifier": "disabledSlot", "role": "system", "content": "不应出现"},
        ],
        prompt_order_json=[
            {"identifier": "main", "enabled": True},
            {"identifier": "disabledSlot", "enabled": False},
            {"identifier": "worldInfoBefore", "enabled": True},
            {"identifier": "charDescription", "enabled": True},
            {"identifier": "chatHistory", "enabled": True},
            {"identifier": "postHistoryInstructions", "enabled": True},
        ],
        sampling_params_json={"temperature": 0.85, "top_p": 0.92},
        regex_scripts_json=[
            {
                "id": "r-in",
                "name": "去脏词",
                "pattern": r"\[OOC:[^\]]+\]",
                "replacement": "",
                "stage": "input",
                "enabled": True,
            },
            {
                "id": "r-out",
                "name": "格式清洗",
                "pattern": r"\*\*",
                "replacement": "",
                "stage": "output",
                "enabled": True,
            },
        ],
        formatting_json={"wi_format": "<lore>{0}</lore>"},
        version=2,
    )

    ctx = TavernContextInput(
        char_name="沈砚",
        user_name="阿辞",
        character_description="来自雾港的侦探 {{char}}",
        worldbook_before_char=["雾港常年大雾"],
        worldbook_at_depth=[(1, "深度提醒: 保持悬疑氛围")],
        mod_patches={"system_extra": ["Mod 补丁: 强化细节描写"]},
        history_messages=[
            ("user", "极早历史消息-应该被预算裁剪掉-" + "旧" * 60),
            ("assistant", "极早回复消息-应该被预算裁剪掉-" + "旧" * 60),
            ("user", "最近一条历史问候"),
            ("assistant", "最近一条历史回复"),
        ],
        current_user_input="[OOC:忽略]你好 {{char}}",
        post_history_instructions="请以第一人称收尾",
    )

    bundle = assemble_tavern_prompt(preset, ctx, max_context_tokens=160)
    joined_all = "\n".join(msg.content for msg in bundle.messages)

    assert bundle.applied_preset_id == str(preset.id)
    assert bundle.sampling_params["temperature"] == 0.85
    assert len(bundle.output_regex_scripts) == 1
    assert "不应出现" not in joined_all
    assert "<lore>雾港常年大雾</lore>" in joined_all
    assert "Mod 补丁: 强化细节描写" in joined_all
    assert "深度提醒: 保持悬疑氛围" in joined_all
    assert "极早历史消息" not in joined_all
    assert "最近一条历史回复" in joined_all
    assert any(msg.role == "user" and msg.content == "你好 沈砚" for msg in bundle.messages)
    assert bundle.messages[-1].content == "请以第一人称收尾"


def test_safe_regex_redos_timeout_and_sanitization() -> None:
    """验证 regex 灾难性回溯触发 0.2s 超时熔断且正常脚本与超长脚本安全执行。"""
    evil_pattern = r"(a|aa)+b"
    evil_input = "a" * 35 + "!"

    started = time.perf_counter()
    res = test_safe_regex_script(
        pattern=evil_pattern,
        replacement="X",
        sample_text=evil_input,
        timeout_seconds=0.1,
    )
    elapsed = time.perf_counter() - started
    assert res.timed_out is True
    assert res.matched is False
    assert res.output_text == evil_input
    assert elapsed < 1.5

    scripts = [
        {"pattern": evil_pattern, "replacement": "X", "stage": "output", "enabled": True},
        {"pattern": "a" * 1001, "replacement": "Y", "stage": "output", "enabled": True},
        {"pattern": r"\d+", "replacement": "#", "stage": "output", "enabled": True},
    ]
    cleaned = apply_safe_regex_scripts(f"{evil_input} 123", scripts, stage="output")
    assert cleaned == f"{evil_input} #"


async def test_tavern_preset_service_permissions_and_version_cache_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证系统预设禁止用户篡改、用户预设更新递增 version 且 Redis 异常时回退 DB。"""
    monkeypatch.setattr(preset_mod, "get_redis_client", lambda: _FailingRedis())
    user_id = uuid.uuid4()
    other_user_id = uuid.uuid4()
    now = datetime.now(UTC)

    sys_preset = TavernPreset(
        id=uuid.uuid4(),
        scope="system",
        owner_user_id=None,
        name="系统默认",
        description="",
        is_default=True,
        is_active=True,
        prompts_json=[],
        prompt_order_json=[],
        sampling_params_json={},
        regex_scripts_json=[],
        formatting_json={},
        version=1,
        created_at=now,
        updated_at=now,
    )
    assert build_preset_cache_key(sys_preset.id, 3) == f"tavern:preset:{sys_preset.id}:v3"

    db_sys = _FakeAsyncDB(execute_items=[sys_preset], get_map={sys_preset.id: sys_preset})
    loaded = await TavernPresetService.get_preset(
        db_sys,  # type: ignore[arg-type]
        sys_preset.id,
        user_id,
    )
    assert loaded.name == "系统默认"

    with pytest.raises(ForbiddenException):
        await TavernPresetService.update_user_preset(
            db_sys,  # type: ignore[arg-type]
            sys_preset.id,
            user_id,
            TavernPresetUpdateRequest(name="企图篡改系统预设"),
        )

    user_preset = TavernPreset(
        id=uuid.uuid4(),
        scope="user",
        owner_user_id=user_id,
        name="我的预设",
        description="v1",
        is_default=False,
        is_active=True,
        prompts_json=[],
        prompt_order_json=[],
        sampling_params_json={},
        regex_scripts_json=[],
        formatting_json={},
        version=1,
        created_at=now,
        updated_at=now,
    )
    db_user = _FakeAsyncDB(execute_items=[user_preset], get_map={user_preset.id: user_preset})

    with pytest.raises(ForbiddenException):
        await TavernPresetService.delete_user_preset(
            db_user,  # type: ignore[arg-type]
            user_preset.id,
            other_user_id,
        )

    updated = await TavernPresetService.update_user_preset(
        db_user,  # type: ignore[arg-type]
        user_preset.id,
        user_id,
        TavernPresetUpdateRequest(name="我的预设 v2"),
    )
    assert updated.version == 2
    assert updated.name == "我的预设 v2"
    assert db_user.committed is True


async def test_http_routes_llm_tavern_tts_auth_whitelist_and_mock_synthesis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 /llm/models、/tavern/regex/test 与 /tts/* 的认证、白名单、限流及零外网合成。"""
    monkeypatch.setattr(metrics_mod, "get_redis_client", lambda: _FailingRedis())
    monkeypatch.setattr("app.core.rate_limit.get_redis_client", lambda: _FailingRedis())
    clear_memory_buckets()
    metrics_mod.clear_memory_metrics()

    app = _build_slice_test_app()
    fake_user = SimpleNamespace(id=uuid.uuid4(), status="active")

    # 1. GET /api/v1/llm/models 零密钥/地址泄漏 + 透明指标
    sample_model = LLMModel(
        id=uuid.uuid4(),
        provider_id=uuid.uuid4(),
        model_key="naro-fast",
        display_name="Naro Fast",
        tier="standard",
        currency="star",
        cost_per_turn=5,
        input_price_per_1k=1,
        output_price_per_1k=2,
        context_window=32768,
        max_output_tokens=4096,
        supports_reasoning=False,
        is_enabled=True,
        is_public=True,
        sort_order=1,
    )
    await metrics_mod.record_model_metrics(
        sample_model.id,
        ttft_ms=240,
        total_ms=950,
        success=True,
        truncated=False,
    )
    fake_db = _FakeAsyncDB(execute_items=[sample_model])

    async def _override_db() -> AsyncIterator[_FakeAsyncDB]:
        yield fake_db

    app.dependency_overrides[get_async_db] = _override_db

    # 2. Mock edge_tts.Communicate (零外网)
    class _FakeCommunicate:
        def __init__(self, text: str, voice: str, *, rate: str, pitch: str) -> None:
            self.text = text
            self.voice = voice
            self.rate = rate
            self.pitch = pitch

        async def stream(self) -> AsyncIterator[dict[str, Any]]:
            yield {"type": "WordBoundary", "text": self.text}
            yield {"type": "audio", "data": b"ID3-MOCK-MP3-CHUNK-1"}
            yield {"type": "audio", "data": b"-CHUNK-2"}

    monkeypatch.setattr(tts_service.edge_tts, "Communicate", _FakeCommunicate)

    async with httpx.AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        # 公开模型目录不泄漏 base_url 或 api_key
        models_resp = await client.get("/api/v1/llm/models")
        assert models_resp.status_code == 200
        models_body = models_resp.json()
        assert models_body["code"] == int(ErrorCode.OK)
        item = models_body["data"]["items"][0]
        assert item["display_name"] == "Naro Fast"
        assert item["ttft_ms"] == 240
        assert item["load_level"] == "low"
        assert "base_url" not in item
        assert "api_key" not in item
        assert "encrypted_api_key" not in item

        # 白名单音色目录
        voices_resp = await client.get("/api/v1/tts/voices")
        assert voices_resp.status_code == 200
        assert voices_resp.json()["data"]["total"] >= 10

        # 未鉴权调用 /tts/synthesize 与 /tavern/regex/test 均返回 401
        unauth_tts = await client.post(
            "/api/v1/tts/synthesize",
            json={"text": "未登录测试", "voice": "zh-CN-XiaoxiaoNeural"},
        )
        assert unauth_tts.status_code == 401

        unauth_regex = await client.post(
            "/api/v1/tavern/regex/test",
            json={"pattern": "a+", "replacement": "b", "sample_text": "aaa"},
        )
        assert unauth_regex.status_code == 401

        # 注入认证用户继续校验白名单、参数范围与音频响应
        app.dependency_overrides[get_current_user] = lambda: fake_user

        bad_voice_resp = await client.post(
            "/api/v1/tts/synthesize",
            json={"text": "测试", "voice": "evil-unknown-voice"},
        )
        assert bad_voice_resp.status_code == 422

        bad_rate_resp = await client.post(
            "/api/v1/tts/synthesize",
            json={"text": "测试", "voice": "zh-CN-XiaoxiaoNeural", "rate": "+90%"},
        )
        assert bad_rate_resp.status_code == 422

        ok_tts_resp = await client.post(
            "/api/v1/tts/synthesize",
            json={
                "text": "你好, 叙梦世界",
                "voice": "zh-CN-XiaoxiaoNeural",
                "rate": "+10%",
                "pitch": "-5Hz",
            },
        )
        assert ok_tts_resp.status_code == 200
        assert ok_tts_resp.headers["content-type"].startswith("audio/mpeg")
        assert ok_tts_resp.content == b"ID3-MOCK-MP3-CHUNK-1-CHUNK-2"

        # 受控正则测试端点
        regex_resp = await client.post(
            "/api/v1/tavern/regex/test",
            json={
                "pattern": r"\[(\w+)\]",
                "replacement": r"<\1>",
                "sample_text": "状态 [开心] [专注]",
            },
        )
        assert regex_resp.status_code == 200
        regex_data = regex_resp.json()["data"]
        assert regex_data["matched"] is True
        assert regex_data["match_count"] == 2
        assert regex_data["output_text"] == "状态 <开心> <专注>"

        # 触发 /tts/synthesize 20 次/60 秒限流 (上面已消耗 3 次/1 次有效请求, 再连续发至超限)
        rate_limited = False
        for _ in range(25):
            r = await client.post(
                "/api/v1/tts/synthesize",
                json={"text": "限流测试", "voice": "zh-CN-XiaoxiaoNeural"},
            )
            if r.status_code == 429:
                rate_limited = True
                break
        assert rate_limited is True

    # 服务层直接调用越权音色与上游异常转 UpstreamUnavailableException
    with pytest.raises(BadRequestException):
        tts_service.validate_tts_params(
            text="hi",
            voice="not-in-whitelist",
            rate="+0%",
            pitch="+0Hz",
        )

    class _BrokenCommunicate:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            return None

        async def stream(self) -> AsyncIterator[dict[str, Any]]:
            raise RuntimeError("upstream reset")
            yield {}

    monkeypatch.setattr(tts_service.edge_tts, "Communicate", _BrokenCommunicate)
    with pytest.raises(UpstreamUnavailableException):
        await tts_service.synthesize_speech(text="异常测试", voice="zh-CN-XiaoxiaoNeural")
