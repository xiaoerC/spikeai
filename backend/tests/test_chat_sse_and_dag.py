"""Chat SSE 三段短事务、叙事状态机、6 步管线、DAG 分支树与运行时绑定单元测试。

零外部数据库与零外网调用, 覆盖:
- 三段短事务连接计数核心断言 (Stage 2 推流全程活跃 DB 连接数为 0, Stage 3 开新短事务)
- 正常完成路径: 预冻结 -> 推流 -> 按实耗 settle_chat_freeze 退差 -> 完整 done (usage + billing)
- 上游异常路径: Stage 2 抛错 -> Stage 3 新短事务 refund_chat_freeze 全额退款 -> error 帧
- Abort 中止路径: 推流中途触发 request_stop_stream -> 立即中止并以 finish_reason=aborted 结算
- NarrativeDeltaFilter 跨 chunk 剥离零正文泄漏、merge_narrative_delta 6-Tab 与 38 项默认变量
- DAG 拓扑构建 build_dag_topology、祖先链回溯、fork_branch 与 truncate_branch (保护共享祖先)
- 默认运行时适配器与真实世界书/Mod/酒馆装配器/受控正则/LLM 网关零偏差对接验证
"""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import BadRequestException, ForbiddenException
from app.models.character import Character, CharacterMetrics
from app.models.chat import (
    ChatControlPanel,
    ChatMessage,
    ChatNarrativeState,
    ChatSession,
    StoryBranch,
)
from app.models.tavern import TavernPreset
from app.models.user import UserWallet, WalletTransaction
from app.schemas.chat import ChatStreamRequest
from app.schemas.llm import LLMStreamChunk, ResolvedLLMTarget
from app.schemas.mod import ActiveModPatchSummary
from app.schemas.world_book import WorldBookRecallResult
from app.services.chat.narrative_defaults import (
    DEFAULT_CONTROL_VARIABLES,
    merge_control_variables,
    sanitize_semantic_text,
)
from app.services.chat.narrative_engine import (
    NarrativeDeltaFilter,
    merge_narrative_delta,
    serialize_narrative_state_prompt,
)
from app.services.chat.pipeline_runtime import (
    ActiveModPatchSnapshot,
    PipelineDependencies,
    PromptMessage,
    TavernAssemblePayload,
    WorldBookRecallSnapshot,
    build_default_pipeline_dependencies,
    build_tavern_context_input,
    normalize_assembled_result,
)
from app.services.chat.prompt_pipeline import (
    PipelineContext,
    run_prompt_pipeline,
)
from app.services.chat.stream_orchestrator import (
    orchestrate_chat_stream,
    prepare_stream_stage1,
    stream_prepared_chat,
)
from app.services.chat.stream_protocol import (
    StreamRuntimeDeps,
    build_default_stream_deps,
    clear_all_stream_states,
    extract_chunk_fields,
    request_stop_stream,
    validate_chat_idempotency_key,
)
from app.services.tavern.pipeline_assembler import TavernContextInput
from app.services.tree_service import (
    build_dag_topology,
    fork_branch,
    resolve_ancestor_chain_in_memory,
    truncate_branch,
)
from app.services.wallet_service import WalletService


class _OfflineRedis:
    """模拟 Redis 离线以验证 Abort 总线本地降级集合。"""

    async def exists(self, *_args: object) -> int:
        raise RedisConnectionError("redis offline")

    async def set(self, *_args: object, **_kwargs: object) -> bool:
        raise RedisConnectionError("redis offline")

    async def publish(self, *_args: object) -> int:
        raise RedisConnectionError("redis offline")


class _FakeScalarSeq:
    """轻量模拟 SQLAlchemy ScalarResult。"""

    def __init__(self, items: list[Any]) -> None:
        self._items = items

    def all(self) -> list[Any]:
        return list(self._items)


class _FakeResult:
    """轻量模拟 SQLAlchemy AsyncResult。"""

    def __init__(self, items: list[Any]) -> None:
        self._items = items

    def scalar_one_or_none(self) -> Any:
        return self._items[0] if self._items else None

    def scalar_one(self) -> Any:
        return self._items[0]

    def scalars(self) -> _FakeScalarSeq:
        return _FakeScalarSeq(self._items)

    def all(self) -> list[Any]:
        return list(self._items)


@dataclass
class _InMemoryStore:
    """面向 Chat SSE 与 DAG 单测的纯内存实体仓储。"""

    sessions: dict[uuid.UUID, ChatSession] = field(default_factory=dict)
    branches: dict[uuid.UUID, StoryBranch] = field(default_factory=dict)
    messages: dict[uuid.UUID, ChatMessage] = field(default_factory=dict)
    characters: dict[uuid.UUID, Character] = field(default_factory=dict)
    metrics: dict[uuid.UUID, CharacterMetrics] = field(default_factory=dict)
    narrative_states: dict[uuid.UUID, ChatNarrativeState] = field(default_factory=dict)
    presets: dict[uuid.UUID, TavernPreset] = field(default_factory=dict)
    wallets: dict[uuid.UUID, UserWallet] = field(default_factory=dict)


class _TrackedTxContext:
    """记录短事务 begin/commit/rollback 生命周期。"""

    def __init__(self, factory: _TrackedSessionFactory) -> None:
        self._factory = factory

    async def __aenter__(self) -> _TrackedTxContext:
        self._factory.tx_begins += 1
        return self

    async def __aexit__(self, exc_type: object, _exc: object, _tb: object) -> None:
        if exc_type is None:
            self._factory.tx_commits += 1
        else:
            self._factory.tx_rollbacks += 1


class _TrackedAsyncSession:
    """追踪活跃连接数的内存 AsyncSession 替身。"""

    def __init__(self, store: _InMemoryStore, factory: _TrackedSessionFactory) -> None:
        self._store = store
        self._factory = factory
        self.session_seq: int = 0

    async def __aenter__(self) -> _TrackedAsyncSession:
        self._factory.total_opened += 1
        self._factory.active_connections += 1
        self._factory.max_concurrent_connections = max(
            self._factory.max_concurrent_connections,
            self._factory.active_connections,
        )
        self.session_seq = self._factory.total_opened
        self._factory.opened_session_ids.append(id(self))
        return self

    async def __aexit__(self, *_args: object) -> None:
        self._factory.active_connections -= 1
        self._factory.total_closed += 1

    def begin(self) -> _TrackedTxContext:
        return _TrackedTxContext(self._factory)

    def add(self, obj: Any) -> None:
        if isinstance(obj, ChatSession):
            self._store.sessions[obj.id] = obj
        elif isinstance(obj, StoryBranch):
            self._store.branches[obj.id] = obj
        elif isinstance(obj, ChatMessage):
            self._store.messages[obj.id] = obj
        elif isinstance(obj, ChatNarrativeState):
            self._store.narrative_states[obj.session_id] = obj

    def add_all(self, objs: Sequence[Any]) -> None:
        for obj in objs:
            self.add(obj)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        self._factory.tx_commits += 1

    async def execute(self, stmt: Any) -> _FakeResult:
        """按查询目标实体与谓词参数从内存仓储精准返回记录。"""
        compiled = stmt.compile()
        params: Mapping[str, Any] = compiled.params
        descs = getattr(stmt, "column_descriptions", ())
        entity = descs[0].get("entity") if descs else None
        target_id = next(
            (v for k, v in params.items() if k.startswith("id_") and isinstance(v, uuid.UUID)),
            None,
        )
        session_param = next(
            (
                v
                for k, v in params.items()
                if k.startswith("session_id_") and isinstance(v, uuid.UUID)
            ),
            None,
        )
        user_param = next(
            (v for k, v in params.items() if k.startswith("user_id_") and isinstance(v, uuid.UUID)),
            None,
        )
        char_param = next(
            (
                v
                for k, v in params.items()
                if k.startswith("character_id_") and isinstance(v, uuid.UUID)
            ),
            None,
        )

        if entity is ChatSession:
            if target_id is not None:
                found = self._store.sessions.get(target_id)
                return _FakeResult([found] if found is not None else [])
            return _FakeResult(list(self._store.sessions.values()))

        if entity is StoryBranch:
            if target_id is not None:
                found_b = self._store.branches.get(target_id)
                if found_b is not None and (
                    session_param is None or found_b.session_id == session_param
                ):
                    return _FakeResult([found_b])
                return _FakeResult([])
            items = [
                b
                for b in self._store.branches.values()
                if session_param is None or b.session_id == session_param
            ]
            return _FakeResult(items)

        if entity is ChatMessage:
            if target_id is not None:
                found_m = self._store.messages.get(target_id)
                if found_m is not None and (
                    session_param is None or found_m.session_id == session_param
                ):
                    return _FakeResult([found_m])
                return _FakeResult([])
            items_m = [
                m
                for m in self._store.messages.values()
                if not m.is_deleted and (session_param is None or m.session_id == session_param)
            ]
            return _FakeResult(items_m)

        if entity is Character:
            found_c = self._store.characters.get(target_id) if target_id is not None else None
            return _FakeResult([found_c] if found_c is not None else [])

        if entity is CharacterMetrics:
            found_cm = self._store.metrics.get(char_param) if char_param is not None else None
            return _FakeResult([found_cm] if found_cm is not None else [])

        if entity is ChatNarrativeState:
            found_ns = (
                self._store.narrative_states.get(session_param)
                if session_param is not None
                else None
            )
            return _FakeResult([found_ns] if found_ns is not None else [])

        if entity is TavernPreset:
            if target_id is not None:
                found_p = self._store.presets.get(target_id)
                return _FakeResult([found_p] if found_p is not None else [])
            defaults = [p for p in self._store.presets.values() if p.is_default and p.is_active]
            return _FakeResult(defaults)

        if entity is UserWallet:
            found_w = self._store.wallets.get(user_param) if user_param is not None else None
            return _FakeResult([found_w] if found_w is not None else [])

        return _FakeResult([])


class _TrackedSessionFactory:
    """可追踪活跃数据库连接数与短事务开关次数的模拟 session_factory。"""

    def __init__(self, store: _InMemoryStore) -> None:
        self.store = store
        self.active_connections: int = 0
        self.max_concurrent_connections: int = 0
        self.total_opened: int = 0
        self.total_closed: int = 0
        self.tx_begins: int = 0
        self.tx_commits: int = 0
        self.tx_rollbacks: int = 0
        self.opened_session_ids: list[int] = []

    def __call__(self) -> _TrackedAsyncSession:
        return _TrackedAsyncSession(self.store, self)


def _parse_sse_frames(raw_frames: Sequence[str]) -> list[tuple[str, dict[str, Any]]]:
    """解析标准 ``event: ...\\ndata: {...}\\n\\n`` 帧列表。"""
    parsed: list[tuple[str, dict[str, Any]]] = []
    for frame in raw_frames:
        event_name = ""
        data_line = ""
        for line in frame.strip().splitlines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_line = line.split(":", 1)[1].strip()
        parsed.append((event_name, json.loads(data_line)))
    return parsed


def _make_resolved_target(
    *,
    cost_per_turn: int = 100,
    input_price_per_1k: int = 10,
    output_price_per_1k: int = 20,
    currency: str = "star",
) -> ResolvedLLMTarget:
    """构造测试用纯内存 ResolvedLLMTarget 实例。"""
    return ResolvedLLMTarget(
        provider_id=uuid.uuid4(),
        provider_name="mock-openai",
        provider_type="openai",
        base_url="https://api.example.com/v1",
        api_key="sk-test-secret",
        custom_headers={},
        timeout_seconds=30,
        allow_local_ollama=False,
        model_id=uuid.uuid4(),
        model_key="mock-gpt-4o",
        display_name="Mock GPT-4o",
        currency=cast(Any, currency),
        cost_per_turn=cost_per_turn,
        input_price_per_1k=input_price_per_1k,
        output_price_per_1k=output_price_per_1k,
        context_window=8192,
        max_output_tokens=1024,
        supports_reasoning=True,
    )


def _seed_chat_fixture(
    *,
    initial_star_coins: int = 500,
) -> tuple[_InMemoryStore, _TrackedSessionFactory, uuid.UUID, ChatSession, StoryBranch]:
    """构造完整会话、主线分支、角色卡、主控台、6-Tab 状态机与钱包内存夹具。"""
    now = datetime.now(UTC)
    user_id = uuid.uuid4()
    char_id = uuid.uuid4()
    session_id = uuid.uuid4()
    branch_id = uuid.uuid4()

    character = Character(
        id=char_id,
        creator_id=user_id,
        name="林绯",
        tagline="雾港侦探",
        description="沉着冷静的旧城区调查员。",
        personality="理性、克制、观察入微",
        scenario="雨夜钟楼下的古董书店",
        first_message="你好, {{user}}。",
        alternate_greetings=[],
        example_dialogues="{{user}}: 线索在哪?\n{{char}}: 在表盘背面。",
        system_prompt="始终保持悬疑电影质感。",
        post_history_instructions="回复结尾留一个轻微悬念。",
        category="mystery",
        status="published",
        created_at=now,
        updated_at=now,
    )
    metrics = CharacterMetrics(
        character_id=char_id,
        chat_count=1,
        message_count=0,
        updated_at=now,
    )
    branch = StoryBranch(
        id=branch_id,
        session_id=session_id,
        name="主线剧情",
        parent_branch_id=None,
        fork_message_id=None,
        head_message_id=None,
        is_default=True,
        status="active",
        created_at=now,
        updated_at=now,
    )
    panel = ChatControlPanel(
        session_id=session_id,
        user_name="沈青",
        user_persona="深夜访客",
        custom_prompt="保持紧凑节奏。",
        variables_json=dict(DEFAULT_CONTROL_VARIABLES),
        memory_blocks_json=[
            {"id": "m1", "title": "旧怀表", "content": "怀表停在凌晨三点。", "enabled": True}
        ],
        text_replacements_json=[],
        bgm_enabled=True,
        tts_voice="",
        version=1,
        created_at=now,
        updated_at=now,
    )
    state = ChatNarrativeState(
        session_id=session_id,
        branch_id=branch_id,
        turn_count=0,
        time_location_json={"location": "古董书店", "weather": "细雨"},
        protagonist_json={"name": "沈青", "health": 100, "energy": 90, "buffs": []},
        relationships_json=[
            {"npc_id": "linfei", "name": "林绯", "affinity": 10, "stance": "neutral"}
        ],
        inventory_json=[],
        quests_json=[],
        events_json=[],
        version=1,
        created_at=now,
        updated_at=now,
    )
    session = ChatSession(
        id=session_id,
        user_id=user_id,
        character_id=char_id,
        title="雾港之夜",
        active_branch_id=branch_id,
        model_id=None,
        preset_id=None,
        mounted_worldbook_ids=[],
        message_count=0,
        is_pinned=False,
        is_archived=False,
        last_message_at=None,
        created_at=now,
        updated_at=now,
    )
    session.branches = [branch]
    session.control_panel = panel
    session.narrative_state = state

    wallet = UserWallet(
        user_id=user_id,
        star_coins=initial_star_coins,
        moon_gems=20,
        version=1,
    )

    store = _InMemoryStore(
        sessions={session_id: session},
        branches={branch_id: branch},
        characters={char_id: character},
        metrics={char_id: metrics},
        narrative_states={session_id: state},
        wallets={user_id: wallet},
    )
    factory = _TrackedSessionFactory(store)
    return store, factory, user_id, session, branch


def _build_inmemory_pipeline_deps() -> PipelineDependencies:
    """构造不依赖真实 SQL 查询的纯内存管线依赖 (使用真实酒馆装配器与安全正则)。"""
    real_defaults = build_default_pipeline_dependencies()

    async def _recall(
        _db: AsyncSession,
        *,
        user_id: uuid.UUID,
        character_id: uuid.UUID,
        mounted_worldbook_ids: Sequence[uuid.UUID],
        recent_texts: Sequence[str],
        query_embedding: Sequence[float] | None = None,
        token_budget: int | None = None,
    ) -> WorldBookRecallSnapshot:
        _ = (user_id, character_id, mounted_worldbook_ids, recent_texts, query_embedding)
        _ = token_budget
        return WorldBookRecallSnapshot(
            hits=(),
            hit_worldbook_ids=("wb-clocktower",),
            hit_entry_ids=("entry-1",),
            truncated_count=0,
            degraded_semantic=False,
        )

    async def _mods(_db: AsyncSession, _user_id: uuid.UUID) -> ActiveModPatchSnapshot:
        return ActiveModPatchSnapshot(
            active_mod_ids=("mod-noir",),
            patches_by_anchor={"after_char": ("环境光影偏向电影冷色调。",)},
            regex_rules=(),
            default_variables={"pacing_speed": "slow"},
        )

    return PipelineDependencies(
        recall_worldbooks=_recall,
        get_active_mod_patches=_mods,
        assemble_tavern_prompt=real_defaults.assemble_tavern_prompt,
        apply_safe_regex_scripts=real_defaults.apply_safe_regex_scripts,
    )


# ---------------------------------------------------------------------------
# 1. 三段短事务 SSE: 正常完成 + 连接计数断言 + 实耗退差 + 状态机落盘
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_three_stage_sse_normal_completion_and_zero_db_during_stage2(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 Stage 1 冻结释放连接 -> Stage 2 零 DB 连接推流 -> Stage 3 新短事务按实耗退差结算。"""
    clear_all_stream_states()
    store, factory, user_id, session, branch = _seed_chat_fixture(initial_star_coins=500)
    target = _make_resolved_target(cost_per_turn=100, input_price_per_1k=10, output_price_per_1k=20)
    wallet = store.wallets[user_id]

    monkeypatch.setattr("app.services.chat.stream_protocol.get_redis_client", _OfflineRedis)
    monkeypatch.setattr(
        "app.services.chat.stream_orchestrator.get_branch_ancestor_chain",
        _async_return([]),
    )

    freeze_calls: list[dict[str, Any]] = []
    settle_calls: list[dict[str, Any]] = []
    stage2_observed_active_db: list[int] = []

    async def _fake_freeze(
        _db: AsyncSession,
        uid: uuid.UUID,
        currency: str,
        amount: int,
        idempotency_key: str,
        run_id: str,
        description: str = "",
    ) -> WalletTransaction:
        assert factory.active_connections == 1
        wallet.star_coins -= amount
        tx = WalletTransaction(
            id=uuid.uuid4(),
            user_id=uid,
            tx_type="chat_freeze",
            currency=currency,
            amount=-amount,
            balance_after=wallet.star_coins,
            idempotency_key=idempotency_key,
            reference_type="chat_run",
            reference_id=run_id,
            description=description,
        )
        freeze_calls.append({"amount": amount, "idem": idempotency_key, "tx_id": tx.id})
        return tx

    async def _fake_settle(
        _db: AsyncSession,
        freeze_tx_id: uuid.UUID,
        actual_amount: int,
        idempotency_key: str,
        description: str = "",
    ) -> WalletTransaction | None:
        assert factory.active_connections == 1
        assert factory.total_opened == 2
        diff = 100 - actual_amount
        wallet.star_coins += diff
        settle_calls.append(
            {
                "freeze_tx_id": freeze_tx_id,
                "actual_amount": actual_amount,
                "refund_diff": diff,
                "idem": idempotency_key,
            }
        )
        return WalletTransaction(
            id=uuid.uuid4(),
            user_id=user_id,
            tx_type="chat_refund",
            currency="star",
            amount=diff,
            balance_after=wallet.star_coins,
            idempotency_key=idempotency_key,
            related_tx_id=freeze_tx_id,
            description=description,
        )

    monkeypatch.setattr(WalletService, "freeze_for_chat", staticmethod(_fake_freeze))
    monkeypatch.setattr(WalletService, "settle_chat_freeze", staticmethod(_fake_settle))

    async def _resolve(_db: AsyncSession, *_args: Any, **_kwargs: Any) -> ResolvedLLMTarget:
        return target

    async def _stream(
        _target: Any,
        _messages: Sequence[Any],
        *,
        sampling_params: Mapping[str, Any] | None = None,
        abort_check: Any = None,
    ) -> AsyncIterator[LLMStreamChunk]:
        _ = (sampling_params, abort_check)
        # 在上游生成器每一次产出分片时强断言活跃 DB 连接数严格等于 0
        chunks = [
            LLMStreamChunk(delta_thinking="分析怀表线索"),
            LLMStreamChunk(delta_text="她推开木门,<narr"),
            LLMStreamChunk(
                delta_text='ative_delta>{"protagonist":{"mood":"警觉","health_delta":-5},'
                '"inventory":[{"item_id":"watch","name":"旧怀表","quantity":1}]}'
                "</narrative_delta>雨水顺着帽檐滑落。",
                finish_reason="stop",
                prompt_tokens=1000,
                completion_tokens=1000,
            ),
        ]
        for ch in chunks:
            stage2_observed_active_db.append(factory.active_connections)
            assert factory.active_connections == 0
            assert factory.total_opened == 1
            yield ch

    real_stream_deps = build_default_stream_deps()
    deps = StreamRuntimeDeps(
        resolve_llm_target=_resolve,
        stream_llm_completion=_stream,
        calculate_actual_cost=real_stream_deps.calculate_actual_cost,
        pipeline_deps=_build_inmemory_pipeline_deps(),
    )

    raw_frames: list[str] = []
    async for frame in orchestrate_chat_stream(
        session_factory=cast(async_sessionmaker[AsyncSession], factory),
        user_id=user_id,
        session_id=session.id,
        request=ChatStreamRequest(content="推开古董书店的门"),
        idempotency_key="idem-normal-001",
        request_id="req-normal-001",
        deps=deps,
        heartbeat_interval=5.0,
    ):
        event_name = frame.splitlines()[0].split(":", 1)[1].strip()
        if event_name in ("meta", "thinking", "delta"):
            stage2_observed_active_db.append(factory.active_connections)
            assert factory.active_connections == 0
            assert factory.total_opened == 1
        raw_frames.append(frame)

    events = _parse_sse_frames(raw_frames)
    event_names = [name for name, _ in events]
    assert event_names[0] == "meta"
    assert "thinking" in event_names
    assert "delta" in event_names
    assert event_names[-1] == "done"

    # 1. 三段短事务强断言: Stage 1 + Stage 3 共 2 个独立短事务, Stage 2 全程 0 DB 连接
    assert stage2_observed_active_db and all(c == 0 for c in stage2_observed_active_db)
    assert factory.total_opened == 2
    assert factory.total_closed == 2
    assert factory.active_connections == 0
    assert factory.opened_session_ids[0] != factory.opened_session_ids[1]
    assert factory.tx_commits == 2

    # 2. 正文零 <narrative_delta> 泄漏
    visible_text = "".join(data["delta"] for name, data in events if name == "delta")
    assert visible_text == "她推开木门,雨水顺着帽檐滑落。"
    assert "<narrative_delta>" not in visible_text

    # 3. 实耗费用计算 (1000*10/1000 + 1000*20/1000 = 30) 与退差 70
    assert len(freeze_calls) == 1
    assert len(settle_calls) == 1
    assert settle_calls[0]["actual_amount"] == 30
    assert settle_calls[0]["refund_diff"] == 70

    done_payload = events[-1][1]
    assert done_payload["finish_reason"] == "stop"
    assert done_payload["usage"] == {"prompt_tokens": 1000, "completion_tokens": 1000}
    assert done_payload["billing"]["charged_star_coins"] == 30
    assert done_payload["billing"]["refunded_star_coins"] == 70
    assert done_payload["billing"]["balance_star_coins"] == 470

    # 4. Stage 3 落盘消息、分支 head 与 6-Tab 状态机增量合并校验
    assistant_id = uuid.UUID(done_payload["assistant_message_id"])
    assistant_msg = store.messages[assistant_id]
    assert assistant_msg.status == "completed"
    assert assistant_msg.content == "她推开木门,雨水顺着帽檐滑落。"
    assert assistant_msg.thinking_content == "分析怀表线索"
    assert assistant_msg.charged_amount == 30
    assert branch.head_message_id == assistant_id
    assert session.message_count == 2

    nav_state = store.narrative_states[session.id]
    assert nav_state.turn_count == 1
    assert nav_state.version == 2
    assert nav_state.protagonist_json["mood"] == "警觉"
    assert nav_state.protagonist_json["health"] == 95
    assert len(nav_state.inventory_json) == 1
    assert nav_state.inventory_json[0]["name"] == "旧怀表"


# ---------------------------------------------------------------------------
# 2. 上游异常路径: Stage 2 抛错 -> Stage 3 新短事务全额退款 -> error(refunded=True)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_three_stage_sse_upstream_error_triggers_full_refund(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 Stage 2 上游异常触发 Stage 3 新短事务全额解冻并下发 refunded=True 的 error 帧。"""
    clear_all_stream_states()
    store, factory, user_id, session, _branch = _seed_chat_fixture(initial_star_coins=300)
    target = _make_resolved_target(cost_per_turn=80)
    wallet = store.wallets[user_id]

    monkeypatch.setattr("app.services.chat.stream_protocol.get_redis_client", _OfflineRedis)
    monkeypatch.setattr(
        "app.services.chat.stream_orchestrator.get_branch_ancestor_chain",
        _async_return([]),
    )

    refund_calls: list[dict[str, Any]] = []

    async def _fake_freeze(
        _db: AsyncSession,
        uid: uuid.UUID,
        currency: str,
        amount: int,
        idempotency_key: str,
        run_id: str,
        description: str = "",
    ) -> WalletTransaction:
        wallet.star_coins -= amount
        return WalletTransaction(
            id=uuid.uuid4(),
            user_id=uid,
            tx_type="chat_freeze",
            currency=currency,
            amount=-amount,
            balance_after=wallet.star_coins,
            idempotency_key=idempotency_key,
            reference_id=run_id,
            description=description,
        )

    async def _fake_refund(
        _db: AsyncSession,
        freeze_tx_id: uuid.UUID,
        idempotency_key: str,
        reason: str = "",
    ) -> WalletTransaction:
        assert factory.active_connections == 1
        assert factory.total_opened == 2
        wallet.star_coins += 80
        refund_calls.append(
            {"freeze_tx_id": freeze_tx_id, "idem": idempotency_key, "reason": reason}
        )
        return WalletTransaction(
            id=uuid.uuid4(),
            user_id=user_id,
            tx_type="chat_refund",
            currency="star",
            amount=80,
            balance_after=wallet.star_coins,
            idempotency_key=idempotency_key,
            related_tx_id=freeze_tx_id,
        )

    monkeypatch.setattr(WalletService, "freeze_for_chat", staticmethod(_fake_freeze))
    monkeypatch.setattr(WalletService, "refund_chat_freeze", staticmethod(_fake_refund))

    async def _resolve(_db: AsyncSession, *_args: Any, **_kwargs: Any) -> ResolvedLLMTarget:
        return target

    async def _failing_stream(
        _target: Any,
        _messages: Sequence[Any],
        *,
        sampling_params: Mapping[str, Any] | None = None,
        abort_check: Any = None,
    ) -> AsyncIterator[LLMStreamChunk]:
        _ = (sampling_params, abort_check)
        assert factory.active_connections == 0
        yield LLMStreamChunk(delta_text="半截输出")
        raise RuntimeError("upstream 502 bad gateway")

    deps = StreamRuntimeDeps(
        resolve_llm_target=_resolve,
        stream_llm_completion=_failing_stream,
        calculate_actual_cost=build_default_stream_deps().calculate_actual_cost,
        pipeline_deps=_build_inmemory_pipeline_deps(),
    )

    prepared = await prepare_stream_stage1(
        session_factory=cast(async_sessionmaker[AsyncSession], factory),
        user_id=user_id,
        session_id=session.id,
        request=ChatStreamRequest(content="触发上游错误"),
        idempotency_key="idem-error-002",
        request_id="req-error-002",
        deps=deps,
    )
    assert factory.active_connections == 0
    assert factory.total_opened == 1

    raw_frames = [
        frame
        async for frame in stream_prepared_chat(
            session_factory=cast(async_sessionmaker[AsyncSession], factory),
            prepared=prepared,
            deps=deps,
        )
    ]
    events = _parse_sse_frames(raw_frames)
    assert events[0][0] == "meta"
    assert events[-1][0] == "error"
    err_data = events[-1][1]
    assert err_data["code"] == "UPSTREAM_UNAVAILABLE"
    assert err_data["refunded"] is True
    assert err_data["request_id"] == "req-error-002"

    assert len(refund_calls) == 1
    assert refund_calls[0]["idem"] == "chat:idem-error-002:refund"
    assert wallet.star_coins == 300
    assert store.messages[prepared.assistant_message_id].status == "failed"
    assert store.messages[prepared.assistant_message_id].finish_reason == "error"
    assert factory.total_opened == 2
    assert factory.active_connections == 0


# ---------------------------------------------------------------------------
# 3. Abort 中止路径: 推流中途触发 request_stop_stream -> 立即中止并按 aborted 结算
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_three_stage_sse_abort_mid_stream_and_owner_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证推流中途触发 request_stop_stream 立即停流、校验归属并以 aborted 结算。"""
    clear_all_stream_states()
    store, factory, user_id, session, _branch = _seed_chat_fixture(initial_star_coins=400)
    target = _make_resolved_target(cost_per_turn=50, input_price_per_1k=5, output_price_per_1k=10)
    wallet = store.wallets[user_id]

    monkeypatch.setattr("app.services.chat.stream_protocol.get_redis_client", _OfflineRedis)
    monkeypatch.setattr(
        "app.services.chat.stream_orchestrator.get_branch_ancestor_chain",
        _async_return([]),
    )

    settle_records: list[int] = []

    async def _fake_freeze(
        _db: AsyncSession,
        uid: uuid.UUID,
        currency: str,
        amount: int,
        idempotency_key: str,
        run_id: str,
        description: str = "",
    ) -> WalletTransaction:
        wallet.star_coins -= amount
        return WalletTransaction(
            id=uuid.uuid4(),
            user_id=uid,
            tx_type="chat_freeze",
            currency=currency,
            amount=-amount,
            balance_after=wallet.star_coins,
            idempotency_key=idempotency_key,
            reference_id=run_id,
            description=description,
        )

    async def _fake_settle(
        _db: AsyncSession,
        freeze_tx_id: uuid.UUID,
        actual_amount: int,
        idempotency_key: str,
        description: str = "",
    ) -> WalletTransaction | None:
        diff = 50 - actual_amount
        wallet.star_coins += diff
        settle_records.append(actual_amount)
        return WalletTransaction(
            id=uuid.uuid4(),
            user_id=user_id,
            tx_type="chat_refund",
            currency="star",
            amount=diff,
            balance_after=wallet.star_coins,
            idempotency_key=idempotency_key,
            related_tx_id=freeze_tx_id,
            description=description,
        )

    monkeypatch.setattr(WalletService, "freeze_for_chat", staticmethod(_fake_freeze))
    monkeypatch.setattr(WalletService, "settle_chat_freeze", staticmethod(_fake_settle))

    async def _resolve(_db: AsyncSession, *_args: Any, **_kwargs: Any) -> ResolvedLLMTarget:
        return target

    yielded_count = 0

    async def _multi_chunk_stream(
        _target: Any,
        _messages: Sequence[Any],
        *,
        sampling_params: Mapping[str, Any] | None = None,
        abort_check: Any = None,
    ) -> AsyncIterator[LLMStreamChunk]:
        nonlocal yielded_count
        _ = (sampling_params, abort_check)
        for text in ("第一段内容。", "第二段不应推送。", "第三段不应推送。"):
            yielded_count += 1
            yield LLMStreamChunk(delta_text=text, prompt_tokens=200, completion_tokens=100)

    deps = StreamRuntimeDeps(
        resolve_llm_target=_resolve,
        stream_llm_completion=_multi_chunk_stream,
        calculate_actual_cost=build_default_stream_deps().calculate_actual_cost,
        pipeline_deps=_build_inmemory_pipeline_deps(),
    )

    prepared = await prepare_stream_stage1(
        session_factory=cast(async_sessionmaker[AsyncSession], factory),
        user_id=user_id,
        session_id=session.id,
        request=ChatStreamRequest(content="开始长段描写"),
        idempotency_key="idem-abort-003",
        request_id="req-abort-003",
        deps=deps,
    )

    # 非本人尝试中止应抛出 403 ForbiddenException
    with pytest.raises(ForbiddenException):
        await request_stop_stream(uuid.uuid4(), prepared.run_id)

    raw_frames: list[str] = []
    async for frame in stream_prepared_chat(
        session_factory=cast(async_sessionmaker[AsyncSession], factory),
        prepared=prepared,
        deps=deps,
    ):
        raw_frames.append(frame)
        event_name = frame.splitlines()[0].split(":", 1)[1].strip()
        if event_name == "delta":
            stop_res = await request_stop_stream(user_id, prepared.run_id)
            assert stop_res.aborted is True
            assert stop_res.stream_id == prepared.run_id

    events = _parse_sse_frames(raw_frames)
    deltas = [data["delta"] for name, data in events if name == "delta"]
    assert deltas == ["第一段内容。"]
    assert yielded_count == 1
    assert events[-1][0] == "done"
    assert events[-1][1]["finish_reason"] == "aborted"
    assert store.messages[prepared.assistant_message_id].status == "aborted"
    assert store.messages[prepared.assistant_message_id].content == "第一段内容。"
    assert len(settle_records) == 1
    assert factory.total_opened == 2
    assert factory.active_connections == 0


# ---------------------------------------------------------------------------
# 4. NarrativeDeltaFilter + merge_narrative_delta 6-Tab + 38 项默认主控变量
# ---------------------------------------------------------------------------


def test_narrative_delta_filter_split_chunks_zero_leak() -> None:
    """验证跨 chunk 逐字符切分、代码围栏、非法 JSON 容错与未闭合标签零正文泄漏。"""
    sample = (
        "窗外雷声滚过。<narrative_delta>\n```json\n"
        '{"time_location": {"weather": "暴雨", "location": "钟楼顶层"}}\n'
        "```\n</narrative_delta>她抬头看向钟盘。"
        "<NARRATIVE_DELTA>{not valid json}</NARRATIVE_DELTA>"
        '尾巴文本。<narrative_delta>{"protagonist": {"mood": "紧张"}}'
    )
    flt = NarrativeDeltaFilter()
    emitted: list[str] = []
    # 逐字符喂入, 模拟最极端的跨 chunk 边界切分
    for ch in sample:
        out = flt.feed(ch)
        if out:
            emitted.append(out)
    emitted.append(flt.finalize())

    visible = "".join(emitted)
    assert visible == "窗外雷声滚过。她抬头看向钟盘。尾巴文本。"
    assert "narrative_delta" not in visible.lower()
    assert '"weather"' not in visible

    deltas = flt.extract_deltas()
    assert len(deltas) == 2
    assert deltas[0]["time_location"]["weather"] == "暴雨"
    assert deltas[1]["protagonist"]["mood"] == "紧张"


def test_merge_narrative_delta_six_tabs_and_sanitization() -> None:
    """验证 6-Tab 全量增量合并、样式类净化、上下界钳位、背包删减与摘要序列化。"""
    session_id = uuid.uuid4()
    branch_id = uuid.uuid4()
    state = ChatNarrativeState(
        session_id=session_id,
        branch_id=None,
        turn_count=3,
        time_location_json={"location": "旧码头", "weather": "多云"},
        protagonist_json={
            "name": "旅人",
            "health": 80,
            "energy": 50,
            "buffs": ["疲惫"],
            "attributes": {"洞察": 12},
        },
        relationships_json=[
            {"npc_id": "linfei", "name": "林绯", "affinity": 20, "stance": "neutral"}
        ],
        inventory_json=[
            {"item_id": "key", "name": "铜钥匙", "quantity": 1},
            {"item_id": "torch", "name": "火把", "quantity": 2},
        ],
        quests_json=[
            {"quest_id": "q1", "title": "查明钟楼失窃案", "status": "active", "progress": "1/3"}
        ],
        events_json=[],
        version=1,
        updated_at=datetime.now(UTC),
    )

    patch: dict[str, Any] = {
        "time_location": {
            "location": '<div class="bg-black text-amber-400">钟楼密室</div>',
            "weather": "倾盆大雨",
        },
        "protagonist": {
            "mood": '<span style="color:red">冷静</span>',
            "health_delta": 50,
            "energy_delta": -80,
            "add_buffs": ["专注"],
            "remove_buffs": ["疲惫"],
            "attributes": {"意志": 15},
        },
        "relationships": [
            {"npc_id": "linfei", "affinity_delta": 15, "stance": "trusted"},
            {"npc_id": "guard", "name": "守夜人", "affinity": -120, "stance": "hostile"},
        ],
        "inventory": [
            {"item_id": "key", "quantity_delta": -1},
            {"item_id": "torch", "remove": True},
            {"item_id": "diary", "name": "密码日记", "quantity": 1, "equipped": True},
        ],
        "quests": [
            {"quest_id": "q1", "status": "completed", "progress": "3/3"},
            {"quest_id": "q2", "title": "追踪幕后黑手", "status": "active"},
        ],
        "events": [
            {"event_id": "e1", "title": "钟楼暗格开启", "impact": "主线推进"},
            {"event_id": "e1", "title": "钟楼暗格开启", "impact": "重复应去重"},
        ],
    }

    changed = merge_narrative_delta(state, patch, branch_id=branch_id)
    assert changed is True
    assert state.branch_id == branch_id
    assert state.version == 2
    assert state.time_location_json["location"] == "钟楼密室"
    assert state.protagonist_json["mood"] == "冷静"
    assert state.protagonist_json["health"] == 100
    assert state.protagonist_json["energy"] == 0
    assert state.protagonist_json["buffs"] == ["专注"]
    assert state.protagonist_json["attributes"]["意志"] == 15

    rel_by_id = {r["npc_id"]: r for r in state.relationships_json}
    assert rel_by_id["linfei"]["affinity"] == 35
    assert rel_by_id["linfei"]["stance"] == "trusted"
    assert rel_by_id["guard"]["affinity"] == -100

    assert len(state.inventory_json) == 1
    assert state.inventory_json[0]["item_id"] == "diary"

    q_by_id = {q["quest_id"]: q for q in state.quests_json}
    assert q_by_id["q1"]["status"] == "completed"
    assert q_by_id["q2"]["status"] == "active"
    assert len(state.events_json) == 1

    prompt_summary = serialize_narrative_state_prompt(state, include_delta_protocol=True)
    assert "钟楼密室" in prompt_summary
    assert "密码日记x1" in prompt_summary
    assert "追踪幕后黑手" in prompt_summary
    assert "<narrative_delta>" in prompt_summary


def test_default_control_variables_count_and_coercion() -> None:
    """验证 38 项默认主控变量基线与类型安全合并。"""
    assert len(DEFAULT_CONTROL_VARIABLES) == 38
    merged = merge_control_variables(
        {"pacing_speed": "fast", "dialogue_density": 80, "character_ooc_guard": "false"},
        {
            "dialogue_density": 75.8,
            "writing_style": {"nested": "bad"},
            "state_sync_enabled": "true",
            "custom_flag": 42,
        },
    )
    assert len(merged) == 39
    assert merged["pacing_speed"] == "fast"
    assert merged["dialogue_density"] == 75
    assert merged["character_ooc_guard"] is False
    assert merged["writing_style"] == "cinematic"
    assert merged["state_sync_enabled"] is True
    assert merged["custom_flag"] == 42
    assert sanitize_semantic_text('<p class="px-4 bg-zinc-900">干净正文</p>') == "干净正文"


# ---------------------------------------------------------------------------
# 5. DAG 分支树拓扑构建、祖先链回溯、fork_branch 与 truncate_branch
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_dag_topology_ancestor_chain_fork_and_truncate_protects_shared_ancestors() -> None:
    """验证 DAG 拓扑构建、防环祖先回溯、分支分叉与截断不破坏跨分支共享祖先节点。"""
    now = datetime.now(UTC)
    store, factory, user_id, session, main_branch = _seed_chat_fixture()

    m1 = ChatMessage(
        id=uuid.uuid4(),
        session_id=session.id,
        branch_id=main_branch.id,
        parent_message_id=None,
        role="assistant",
        content="开场白节点",
        status="completed",
        is_deleted=False,
        created_at=now,
    )
    m2 = ChatMessage(
        id=uuid.uuid4(),
        session_id=session.id,
        branch_id=main_branch.id,
        parent_message_id=m1.id,
        role="user",
        content="主线提问 A",
        status="completed",
        is_deleted=False,
        created_at=now + timedelta(seconds=1),
    )
    m3 = ChatMessage(
        id=uuid.uuid4(),
        session_id=session.id,
        branch_id=main_branch.id,
        parent_message_id=m2.id,
        role="assistant",
        content="主线回复 A",
        status="completed",
        is_deleted=False,
        created_at=now + timedelta(seconds=2),
    )
    for m in (m1, m2, m3):
        store.messages[m.id] = m
    main_branch.head_message_id = m3.id
    session.message_count = 3

    # 1. 内存祖先链回溯顺序
    chain = resolve_ancestor_chain_in_memory([m3, m1, m2], m3.id)
    assert [m.id for m in chain] == [m1.id, m2.id, m3.id]

    # 2. 从 m2 分叉出支线 alt_branch 并追加独占后续节点 m4 -> m5
    async with factory() as db:
        forked = await fork_branch(
            cast(AsyncSession, db),
            user_id,
            session.id,
            m2.id,
            "支线-秘密调查",
            switch_to_new=True,
            commit=True,
        )
    assert forked.fork_message_id == m2.id
    assert forked.head_message_id == m2.id
    assert session.active_branch_id == forked.id
    alt_branch = store.branches[forked.id]

    m4 = ChatMessage(
        id=uuid.uuid4(),
        session_id=session.id,
        branch_id=alt_branch.id,
        parent_message_id=m2.id,
        role="user",
        content="支线行动 B",
        status="completed",
        is_deleted=False,
        created_at=now + timedelta(seconds=3),
    )
    m5 = ChatMessage(
        id=uuid.uuid4(),
        session_id=session.id,
        branch_id=alt_branch.id,
        parent_message_id=m4.id,
        role="assistant",
        content="支线结果 B",
        status="completed",
        is_deleted=False,
        created_at=now + timedelta(seconds=4),
    )
    store.messages[m4.id] = m4
    store.messages[m5.id] = m5
    alt_branch.head_message_id = m5.id
    session.message_count = 5

    # 3. 验证 build_dag_topology 完整拓扑
    dag = build_dag_topology(
        [main_branch, alt_branch],
        [m1, m2, m3, m4, m5],
        session_id=session.id,
        active_branch_id=alt_branch.id,
    )
    assert len(dag.nodes) == 5
    assert len(dag.edges) == 4
    node_map = {n.id: n for n in dag.nodes}
    assert node_map[str(m1.id)].is_active_branch is True
    assert node_map[str(m2.id)].is_active_branch is True
    assert node_map[str(m3.id)].is_active_branch is False
    assert node_map[str(m3.id)].is_leaf is True
    assert node_map[str(m3.id)].is_branch_head is True
    assert node_map[str(m5.id)].is_active_branch is True
    assert node_map[str(m5.id)].branch_names == ["支线-秘密调查"]
    fork_edges = [e for e in dag.edges if e.is_fork_edge]
    assert {e.target for e in fork_edges} == {str(m3.id), str(m4.id)}

    # 4. 截断 alt_branch 回退至共享祖先 m1:
    #    m2 被主线分支共享依赖 -> 绝不可删除; 仅支线独占节点 m4/m5 被软删!
    async with factory() as db:
        trunc = await truncate_branch(
            cast(AsyncSession, db),
            user_id,
            session.id,
            alt_branch.id,
            m1.id,
            commit=True,
        )
    assert trunc.branch.head_message_id == m1.id
    assert set(trunc.deleted_message_ids) == {m4.id, m5.id}
    assert trunc.deleted_count == 2
    assert m1.is_deleted is False
    assert m2.is_deleted is False
    assert m3.is_deleted is False
    assert m4.is_deleted is True
    assert m5.is_deleted is True
    assert session.message_count == 3

    # 5. 非法截断节点 (m3 不在 alt_branch 当前祖先链) 应抛 400
    async with factory() as db:
        with pytest.raises(BadRequestException):
            await truncate_branch(
                cast(AsyncSession, db),
                user_id,
                session.id,
                alt_branch.id,
                m3.id,
                commit=True,
            )


# ---------------------------------------------------------------------------
# 6. 默认运行时适配器与真实 2B/2C 模块对接 + 6 步叙事管线端到端验证
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_default_runtime_adapters_match_real_2b_2c_modules() -> None:
    """验证默认运行时适配器无报错导入并与真实 2B/2C 函数签名零偏差对接。"""
    pipe_deps = build_default_pipeline_dependencies()
    stream_deps = build_default_stream_deps()

    # 6.1 验证 build_tavern_context_input 与真实 TavernContextInput + assemble_tavern_prompt
    payload = TavernAssemblePayload(
        char_name="林绯",
        user_name="沈青",
        description="旧城区侦探",
        personality="理性冷静",
        scenario="钟楼雨夜",
        example_dialogues="{{user}}: 你好\n{{char}}: 请坐",
        system_prompt="保持第一流悬疑文风",
        post_history_instructions="控制节奏",
        user_persona="深夜访客",
        custom_prompt="不要替玩家做决定",
        control_directive="[主控叙事参数]\n- 文风=cinematic",
        narrative_state_prompt="[叙事状态机快照 | 回合 #1]",
        memory_blocks=("怀表停在凌晨三点",),
        worldbook_before_char=("雾港是一座蒸汽钟表城。",),
        worldbook_after_char=("钟楼守夜人从不摘下面具。",),
        worldbook_at_depth=((1, "【系统提示】雨势渐大。"),),
        mod_patches_by_anchor={"after_char": ("强调冷暖光影对比。",)},
        history_messages=(
            PromptMessage(role="user", content="我是 {{user}}"),
            PromptMessage(role="assistant", content="欢迎来到雾港, {{user}}。"),
        ),
        user_input="检查怀表背面",
        control_variables=dict(DEFAULT_CONTROL_VARIABLES),
    )
    ctx_input = build_tavern_context_input(payload)
    assert isinstance(ctx_input, TavernContextInput)
    assert ctx_input.character_personality == "理性冷静"
    assert ctx_input.character_scenario == "钟楼雨夜"
    assert ctx_input.character_system_prompt == "保持第一流悬疑文风"
    assert ctx_input.narrative_summary == "[叙事状态机快照 | 回合 #1]"
    assert ctx_input.current_user_input == "检查怀表背面"
    assert ctx_input.history_messages == [
        ("user", "我是 {{user}}"),
        ("assistant", "欢迎来到雾港, {{user}}。"),
    ]

    raw_bundle = pipe_deps.assemble_tavern_prompt(None, payload, max_context_tokens=4096)
    normalized = normalize_assembled_result(raw_bundle)
    joined = "\n".join(m.content for m in normalized.messages)
    assert "旧城区侦探" in joined
    assert "理性冷静" in joined
    assert "雾港是一座蒸汽钟表城" in joined
    assert "[主控叙事参数]" in joined
    assert "欢迎来到雾港, 沈青。" in joined
    assert normalized.messages[-2].content == "检查怀表背面" or any(
        m.role == "user" and m.content == "检查怀表背面" for m in normalized.messages
    )

    # 6.2 验证安全正则适配器与真实 safe_regex 对接 (包含 Mod 的 scope -> stage 归一化)
    mod_style_scripts = [
        {"pattern": "秘密暗号", "replacement": "已加密暗号", "scope": "input", "enabled": True},
        {"pattern": "草稿词", "replacement": "成稿词", "scope": "output", "enabled": True},
    ]
    assert (
        pipe_deps.apply_safe_regex_scripts("发送秘密暗号与草稿词", mod_style_scripts, stage="input")
        == "发送已加密暗号与草稿词"
    )
    out_text = pipe_deps.apply_safe_regex_scripts(
        "发送秘密暗号与草稿词",
        mod_style_scripts,
        stage="output",
    )
    assert out_text == "发送秘密暗号与成稿词"

    # 6.3 验证真实 calculate_actual_cost 与 LLMStreamChunk 字段提取
    target = _make_resolved_target(cost_per_turn=50, input_price_per_1k=10, output_price_per_1k=30)
    assert (
        stream_deps.calculate_actual_cost(target, prompt_tokens=1000, completion_tokens=500) == 25
    )
    assert (
        stream_deps.calculate_actual_cost(target, prompt_tokens=99999, completion_tokens=99999)
        == 50
    )

    chunk = LLMStreamChunk(
        delta_text="可见片段",
        delta_thinking="推理片段",
        finish_reason="stop",
        prompt_tokens=120,
        completion_tokens=45,
    )
    assert extract_chunk_fields(chunk) == ("可见片段", "推理片段", "stop", 120, 45)

    # 6.4 验证真实 recall_worldbooks 与 get_active_mod_patches 适配器零偏差调用
    store, factory, user_id, session, _branch = _seed_chat_fixture()
    async with factory() as db:
        wb_res = await pipe_deps.recall_worldbooks(
            cast(AsyncSession, db),
            user_id=user_id,
            character_id=session.character_id,
            mounted_worldbook_ids=[],
            recent_texts=["测试查询"],
        )
        assert isinstance(wb_res, WorldBookRecallResult)

        mod_res = await pipe_deps.get_active_mod_patches(cast(AsyncSession, db), user_id)
        assert isinstance(mod_res, ActiveModPatchSummary)

    # 6.5 验证 6 步管线完整执行顺序与 context_trace
    async with factory() as db:
        pipe_ctx = PipelineContext(
            db=cast(AsyncSession, db),
            user_id=user_id,
            session=session,
            character=store.characters[session.character_id],
            control_panel=session.control_panel,
            narrative_state=session.narrative_state,
            preset=None,
            history_messages=[],
            raw_user_input="hello 钟楼",
            deps=_build_inmemory_pipeline_deps(),
            max_context_tokens=4096,
        )
        result = await run_prompt_pipeline(pipe_ctx)
    assert result.context_trace["stages"] == [
        "control_variables",
        "worldbook_recall",
        "mod_injection",
        "narrative_state",
        "input_regex",
        "tavern_assemble",
    ]
    assert result.hit_worldbook_ids == ("wb-clocktower",)
    assert result.active_mod_ids == ("mod-noir",)
    assert validate_chat_idempotency_key("  valid-idem-key-123  ") == "valid-idem-key-123"
    with pytest.raises(BadRequestException):
        validate_chat_idempotency_key("short")


def test_resolve_ancestor_chain_cycle_protection_and_deleted_skip() -> None:
    """验证内存祖先链回溯对环引用与软删除节点的防御行为。"""
    session_id = uuid.uuid4()
    branch_id = uuid.uuid4()
    id_a, id_b = uuid.uuid4(), uuid.uuid4()
    node_a = ChatMessage(
        id=id_a,
        session_id=session_id,
        branch_id=branch_id,
        parent_message_id=id_b,
        role="user",
        content="A",
        status="completed",
        is_deleted=False,
    )
    node_b = ChatMessage(
        id=id_b,
        session_id=session_id,
        branch_id=branch_id,
        parent_message_id=id_a,
        role="assistant",
        content="B",
        status="completed",
        is_deleted=False,
    )
    chain = resolve_ancestor_chain_in_memory([node_a, node_b], id_b)
    assert [m.id for m in chain] == [id_a, id_b]

    node_a.is_deleted = True
    chain_after_del = resolve_ancestor_chain_in_memory([node_a, node_b], id_b)
    assert [m.id for m in chain_after_del] == [id_b]


@pytest.mark.asyncio
async def test_three_stage_sse_pre_aborted_zero_output_charges_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证首字前即被中止时零扣费全额退差, 且全程保持 Stage 2 零 DB 连接。"""
    clear_all_stream_states()
    store, factory, user_id, session, _branch = _seed_chat_fixture(initial_star_coins=200)
    target = _make_resolved_target(cost_per_turn=60)
    wallet = store.wallets[user_id]

    monkeypatch.setattr("app.services.chat.stream_protocol.get_redis_client", _OfflineRedis)
    monkeypatch.setattr(
        "app.services.chat.stream_orchestrator.get_branch_ancestor_chain",
        _async_return([]),
    )

    settled_amounts: list[int] = []

    async def _fake_freeze(
        _db: AsyncSession,
        uid: uuid.UUID,
        currency: str,
        amount: int,
        idempotency_key: str,
        run_id: str,
        description: str = "",
    ) -> WalletTransaction:
        wallet.star_coins -= amount
        return WalletTransaction(
            id=uuid.uuid4(),
            user_id=uid,
            tx_type="chat_freeze",
            currency=currency,
            amount=-amount,
            balance_after=wallet.star_coins,
            idempotency_key=idempotency_key,
            reference_id=run_id,
            description=description,
        )

    async def _fake_settle(
        _db: AsyncSession,
        freeze_tx_id: uuid.UUID,
        actual_amount: int,
        idempotency_key: str,
        description: str = "",
    ) -> WalletTransaction | None:
        settled_amounts.append(actual_amount)
        diff = 60 - actual_amount
        wallet.star_coins += diff
        return WalletTransaction(
            id=uuid.uuid4(),
            user_id=user_id,
            tx_type="chat_refund",
            currency="star",
            amount=diff,
            balance_after=wallet.star_coins,
            idempotency_key=idempotency_key,
            related_tx_id=freeze_tx_id,
            description=description,
        )

    monkeypatch.setattr(WalletService, "freeze_for_chat", staticmethod(_fake_freeze))
    monkeypatch.setattr(WalletService, "settle_chat_freeze", staticmethod(_fake_settle))

    async def _resolve(_db: AsyncSession, *_args: Any, **_kwargs: Any) -> ResolvedLLMTarget:
        return target

    async def _never_called_stream(*_args: Any, **_kwargs: Any) -> AsyncIterator[LLMStreamChunk]:
        if False:
            yield LLMStreamChunk()

    deps = StreamRuntimeDeps(
        resolve_llm_target=_resolve,
        stream_llm_completion=_never_called_stream,
        calculate_actual_cost=build_default_stream_deps().calculate_actual_cost,
        pipeline_deps=_build_inmemory_pipeline_deps(),
    )
    prepared = await prepare_stream_stage1(
        session_factory=cast(async_sessionmaker[AsyncSession], factory),
        user_id=user_id,
        session_id=session.id,
        request=ChatStreamRequest(content="立即中止"),
        idempotency_key="idem-preabort-004",
        deps=deps,
    )
    await request_stop_stream(user_id, prepared.run_id)

    raw_frames = [
        frame
        async for frame in stream_prepared_chat(
            session_factory=cast(async_sessionmaker[AsyncSession], factory),
            prepared=prepared,
            deps=deps,
        )
    ]
    events = _parse_sse_frames(raw_frames)
    assert [name for name, _ in events] == ["meta", "done"]
    assert events[-1][1]["finish_reason"] == "aborted"
    assert events[-1][1]["billing"]["charged_star_coins"] == 0
    assert events[-1][1]["billing"]["refunded_star_coins"] == 60
    assert settled_amounts == [0]
    assert wallet.star_coins == 200
    assert factory.total_opened == 2
    assert factory.active_connections == 0


def _async_return(value: Any) -> Any:
    """构造返回固定值的异步桩函数。"""

    async def _inner(*_args: Any, **_kwargs: Any) -> Any:
        return value

    return _inner
