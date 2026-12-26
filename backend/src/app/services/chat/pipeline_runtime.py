"""叙事管线跨模块依赖 Protocol 与默认运行时绑定适配器。

定义管线数据结构、世界书/Mod/正则/酒馆装配器 Protocol 接口, 并以强类型适配器
直接绑定 ``app.services.worldbook.retriever``、``app.services.mod_service``、
``app.services.tavern.safe_regex`` 与 ``app.services.tavern.pipeline_assembler``。

Usage:
    from app.services.chat.pipeline_runtime import (
        PipelineDependencies,
        PromptMessage,
        build_default_pipeline_dependencies,
    )
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final, Literal, Protocol, cast

import regex as re_engine
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tavern import TavernPreset
from app.schemas.chat import ControlVariableValue
from app.services.mod_service import get_active_mod_patches
from app.services.tavern.pipeline_assembler import (
    TavernContextInput,
    assemble_tavern_prompt,
)
from app.services.tavern.safe_regex import apply_safe_regex_scripts
from app.services.worldbook.retriever import recall_worldbooks

logger = logging.getLogger(__name__)

_SAFE_REGEX_TIMEOUT_SEC: Final[float] = 0.05


@dataclass(frozen=True)
class PromptMessage:
    """管线输出的标准消息单元 (与多协议 LLM 网关 ``LLMMessage`` 同构)。"""

    role: str
    content: str


@dataclass(frozen=True)
class WorldBookRecallSnapshot:
    """世界书召回结果的轻量脱库快照。"""

    hits: tuple[Any, ...] = ()
    hit_worldbook_ids: tuple[str, ...] = ()
    hit_entry_ids: tuple[str, ...] = ()
    truncated_count: int = 0
    degraded_semantic: bool = False
    degrade_reason: str = ""


@dataclass(frozen=True)
class ActiveModPatchSnapshot:
    """激活 Mod 多锚点补丁与正则的脱库快照。"""

    active_mod_ids: tuple[str, ...] = ()
    patches_by_anchor: Mapping[str, Sequence[Any]] = field(default_factory=dict)
    regex_rules: tuple[dict[str, Any], ...] = ()
    default_variables: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TavernAssemblePayload:
    """传递给酒馆预设装配器的结构化上下文输入。"""

    char_name: str
    user_name: str
    description: str
    personality: str
    scenario: str
    example_dialogues: str
    system_prompt: str
    post_history_instructions: str
    user_persona: str
    custom_prompt: str
    control_directive: str
    narrative_state_prompt: str
    memory_blocks: tuple[str, ...]
    worldbook_before_char: tuple[str, ...]
    worldbook_after_char: tuple[str, ...]
    worldbook_at_depth: tuple[tuple[int, str], ...]
    mod_patches_by_anchor: Mapping[str, tuple[str, ...]]
    history_messages: tuple[PromptMessage, ...]
    user_input: str
    control_variables: Mapping[str, ControlVariableValue]


@dataclass(frozen=True)
class AssembledPromptResult:
    """酒馆装配输出的标准不可变消息序列与采样参数快照。"""

    messages: tuple[PromptMessage, ...]
    sampling_params: dict[str, Any] = field(default_factory=dict)
    context_trace: dict[str, Any] = field(default_factory=dict)


class WorldBookRecaller(Protocol):
    """单轨世界书召回协议 (对齐 ``app.services.worldbook.retriever.recall_worldbooks``)。"""

    async def __call__(
        self,
        db: AsyncSession,
        *,
        user_id: uuid.UUID,
        character_id: uuid.UUID,
        mounted_worldbook_ids: Sequence[uuid.UUID],
        recent_texts: Sequence[str],
        query_embedding: Sequence[float] | None = None,
        token_budget: int | None = None,
    ) -> Any: ...


class ModPatchLoader(Protocol):
    """激活 Mod 补丁查询协议 (对齐 ``app.services.mod_service.get_active_mod_patches``)。"""

    async def __call__(self, db: AsyncSession, user_id: uuid.UUID) -> Any: ...


class SafeRegexApplier(Protocol):
    """受控安全正则执行协议 (对齐 ``safe_regex.apply_safe_regex_scripts``)。"""

    def __call__(
        self,
        text: str,
        scripts: Sequence[Mapping[str, Any]],
        *,
        stage: str,
    ) -> str: ...


class PromptAssembler(Protocol):
    """酒馆提示词装配协议 (对齐 ``pipeline_assembler.assemble_tavern_prompt``)。"""

    def __call__(
        self,
        preset: TavernPreset | None,
        payload: TavernAssemblePayload,
        *,
        extra_regex_scripts: Sequence[Mapping[str, Any]] | None = None,
        max_context_tokens: int = 32768,
    ) -> Any: ...


@dataclass(frozen=True)
class PipelineDependencies:
    """叙事管线外部依赖容器 (支持生产直接装配与测试纯内存注入)。"""

    recall_worldbooks: WorldBookRecaller
    get_active_mod_patches: ModPatchLoader
    assemble_tavern_prompt: PromptAssembler
    apply_safe_regex_scripts: SafeRegexApplier


def normalize_regex_script(script: Mapping[str, Any]) -> dict[str, Any]:
    """统一规整 Mod 与预设正则脚本键名 (对齐 ``safe_regex`` 的 ``stage/pattern`` 契约)。"""
    normalized: dict[str, Any] = dict(script)
    if "stage" not in normalized and "scope" in normalized:
        normalized["stage"] = normalized["scope"]
    elif "stage" not in normalized and "placement" in normalized:
        normalized["stage"] = normalized["placement"]
    if "pattern" not in normalized and "find_regex" in normalized:
        normalized["pattern"] = normalized["find_regex"]
    if "replacement" not in normalized and "replace_string" in normalized:
        normalized["replacement"] = normalized["replace_string"]
    if normalized.get("disabled") is True:
        normalized["enabled"] = False
    return normalized


def apply_text_replacements(
    text: str,
    rules: Sequence[Mapping[str, Any]],
    *,
    stage: str,
) -> str:
    """按作用范围执行会话级词表替换 (纯文本或限时安全正则)。"""
    result = text
    for rule in rules:
        if rule.get("enabled") is False:
            continue
        scope = str(rule.get("scope", "both")).lower()
        if scope not in ("both", stage.lower()):
            continue
        pattern = str(rule.get("pattern", ""))
        if not pattern:
            continue
        replacement = str(rule.get("replacement", ""))
        if rule.get("is_regex") is True:
            try:
                result = str(
                    re_engine.sub(
                        pattern,
                        replacement,
                        result,
                        timeout=_SAFE_REGEX_TIMEOUT_SEC,
                    )
                )
            except (re_engine.error, TimeoutError) as exc:
                logger.warning("忽略超时或非法词表正则: stage=%s err=%s", stage, exc)
        else:
            result = result.replace(pattern, replacement)
    return result


def build_tavern_context_input(payload: TavernAssemblePayload) -> TavernContextInput:
    """将 ``TavernAssemblePayload`` 精确映射为 ``TavernContextInput``。"""
    mod_patches: dict[str, list[str]] = {
        k: list(v) for k, v in payload.mod_patches_by_anchor.items()
    }
    if payload.control_directive.strip():
        mod_patches.setdefault("control_directive", []).append(payload.control_directive)

    history_tuples: list[tuple[Literal["user", "assistant"], str]] = [
        (cast(Literal["user", "assistant"], m.role), m.content)
        for m in payload.history_messages
        if m.role in ("user", "assistant")
    ]
    return TavernContextInput(
        char_name=payload.char_name,
        user_name=payload.user_name,
        user_persona=payload.user_persona,
        character_description=payload.description,
        character_personality=payload.personality,
        character_scenario=payload.scenario,
        character_system_prompt=payload.system_prompt,
        post_history_instructions=payload.post_history_instructions,
        example_dialogues=payload.example_dialogues,
        custom_prompt=payload.custom_prompt,
        variables=dict(payload.control_variables),
        memory_blocks=list(payload.memory_blocks),
        narrative_summary=payload.narrative_state_prompt,
        worldbook_before_char=list(payload.worldbook_before_char),
        worldbook_after_char=list(payload.worldbook_after_char),
        worldbook_at_depth=list(payload.worldbook_at_depth),
        mod_patches=mod_patches,
        history_messages=history_tuples,
        current_user_input=payload.user_input,
    )


def normalize_assembled_result(raw: Any) -> AssembledPromptResult:
    """将 ``AssembledPromptBundle`` 或测试替身统一规整为不可变 ``AssembledPromptResult``。"""
    if isinstance(raw, AssembledPromptResult):
        return raw
    raw_msgs = getattr(raw, "messages", ())
    messages: list[PromptMessage] = []
    for item in raw_msgs:
        if isinstance(item, PromptMessage):
            messages.append(item)
        elif isinstance(item, Mapping):
            messages.append(
                PromptMessage(
                    role=str(item.get("role", "user")),
                    content=str(item.get("content", "")),
                )
            )
        else:
            messages.append(
                PromptMessage(
                    role=str(getattr(item, "role", "user")),
                    content=str(getattr(item, "content", "")),
                )
            )
    sampling = dict(getattr(raw, "sampling_params", {}) or {})
    trace_raw = getattr(raw, "context_trace", None) or getattr(raw, "trace", None)
    if isinstance(trace_raw, Mapping):
        trace = dict(trace_raw)
    else:
        trace = {
            "assembler": "tavern_pipeline_assembler",
            "estimated_prompt_tokens": int(getattr(raw, "estimated_prompt_tokens", 0) or 0),
            "applied_preset_id": getattr(raw, "applied_preset_id", None),
        }
    return AssembledPromptResult(
        messages=tuple(messages),
        sampling_params=sampling,
        context_trace=trace,
    )


def build_default_pipeline_dependencies() -> PipelineDependencies:
    """构造默认运行时依赖容器, 直接绑定世界书、Mod、受控正则与酒馆装配器。"""

    async def _default_recall_worldbooks(
        db: AsyncSession,
        *,
        user_id: uuid.UUID,
        character_id: uuid.UUID,
        mounted_worldbook_ids: Sequence[uuid.UUID],
        recent_texts: Sequence[str],
        query_embedding: Sequence[float] | None = None,
        token_budget: int | None = None,
    ) -> Any:
        embedding_list = list(query_embedding) if query_embedding is not None else None
        return await recall_worldbooks(
            db,
            user_id=user_id,
            character_id=character_id,
            mounted_worldbook_ids=list(mounted_worldbook_ids),
            recent_texts=list(recent_texts),
            query_embedding=embedding_list,
            token_budget=token_budget,
        )

    async def _default_get_active_mods(db: AsyncSession, user_id: uuid.UUID) -> Any:
        return await get_active_mod_patches(db, user_id)

    def _default_apply_safe_regex(
        text: str,
        scripts: Sequence[Mapping[str, Any]],
        *,
        stage: str,
    ) -> str:
        target_stage: Literal["input", "output"] = (
            "input" if stage.strip().lower() == "input" else "output"
        )
        normalized = [normalize_regex_script(item) for item in scripts]
        return apply_safe_regex_scripts(text, normalized, stage=target_stage)

    def _default_assemble_prompt(
        preset: TavernPreset | None,
        payload: TavernAssemblePayload,
        *,
        extra_regex_scripts: Sequence[Mapping[str, Any]] | None = None,
        max_context_tokens: int = 32768,
    ) -> Any:
        ctx_input = build_tavern_context_input(payload)
        normalized_scripts = (
            [normalize_regex_script(item) for item in extra_regex_scripts]
            if extra_regex_scripts
            else None
        )
        return assemble_tavern_prompt(
            preset,
            ctx_input,
            extra_regex_scripts=normalized_scripts,
            max_context_tokens=max_context_tokens,
        )

    return PipelineDependencies(
        recall_worldbooks=_default_recall_worldbooks,
        get_active_mod_patches=_default_get_active_mods,
        assemble_tavern_prompt=_default_assemble_prompt,
        apply_safe_regex_scripts=_default_apply_safe_regex,
    )


__all__ = [
    "ActiveModPatchSnapshot",
    "AssembledPromptResult",
    "ModPatchLoader",
    "PipelineDependencies",
    "PromptAssembler",
    "PromptMessage",
    "SafeRegexApplier",
    "TavernAssemblePayload",
    "WorldBookRecallSnapshot",
    "WorldBookRecaller",
    "apply_text_replacements",
    "build_default_pipeline_dependencies",
    "build_tavern_context_input",
    "normalize_assembled_result",
    "normalize_regex_script",
]
