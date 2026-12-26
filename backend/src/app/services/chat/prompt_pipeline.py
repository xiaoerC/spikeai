"""六步可插拔叙事提示词装配管线。

严格按确定性顺序串联 6 个独立 ``PromptStage``:
1. ``ControlVariablesStage``: 合并 38 项默认主控变量、Mod 默认覆写与会话自定义值;
2. ``WorldBookRecallStage``: 召回单轨世界书条目并按 ``before_char/after_char/at_depth`` 归档;
3. ``ModInjectionStage``: 加载已激活 Mod 的多锚点提示词补丁、受控正则与默认变量;
4. ``NarrativeStateStage``: 序列化 6-Tab 叙事状态机摘要并附加 ``<narrative_delta>`` 增量协议;
5. ``InputRegexStage``: 对用户输入执行输入侧安全正则与词表替换;
6. ``TavernAssembleStage``: 调用酒馆预设装配器生成有序 ``PromptMessage`` 与上下文追踪元信息。

Usage:
    from app.services.chat.prompt_pipeline import (
        PipelineContext,
        build_default_pipeline_dependencies,
        run_prompt_pipeline,
    )
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.character import Character
from app.models.chat import ChatControlPanel, ChatMessage, ChatNarrativeState, ChatSession
from app.models.tavern import TavernPreset
from app.schemas.chat import ControlVariableValue
from app.services.chat.narrative_engine import (
    merge_control_variables,
    serialize_narrative_state_prompt,
)
from app.services.chat.pipeline_runtime import (
    ActiveModPatchSnapshot,
    AssembledPromptResult,
    ModPatchLoader,
    PipelineDependencies,
    PromptAssembler,
    PromptMessage,
    SafeRegexApplier,
    TavernAssemblePayload,
    WorldBookRecaller,
    WorldBookRecallSnapshot,
    apply_text_replacements,
    build_default_pipeline_dependencies,
    normalize_assembled_result,
    normalize_regex_script,
)

_MAX_SCAN_HISTORY: Final[int] = 10


@dataclass
class PipelineContext:
    """单次对话叙事管线共享上下文 (仅在 Stage 1 短事务内存活)。"""

    db: AsyncSession
    user_id: uuid.UUID
    session: ChatSession
    character: Character
    control_panel: ChatControlPanel | None
    narrative_state: ChatNarrativeState | None
    preset: TavernPreset | None
    history_messages: list[ChatMessage]
    raw_user_input: str
    deps: PipelineDependencies
    max_context_tokens: int = 32768
    control_variables: dict[str, ControlVariableValue] = field(default_factory=dict)
    worldbook_before_char: list[str] = field(default_factory=list)
    worldbook_after_char: list[str] = field(default_factory=list)
    worldbook_at_depth: list[tuple[int, str]] = field(default_factory=list)
    hit_worldbook_ids: list[str] = field(default_factory=list)
    hit_entry_ids: list[str] = field(default_factory=list)
    worldbook_truncated_count: int = 0
    worldbook_degraded_semantic: bool = False
    worldbook_degrade_reason: str = ""
    active_mod_ids: list[str] = field(default_factory=list)
    mod_patches_by_anchor: dict[str, list[str]] = field(default_factory=dict)
    mod_regex_rules: list[dict[str, Any]] = field(default_factory=list)
    mod_default_variables: dict[str, Any] = field(default_factory=dict)
    narrative_state_prompt: str = ""
    processed_user_input: str = ""
    assembled_messages: list[PromptMessage] = field(default_factory=list)
    sampling_params: dict[str, Any] = field(default_factory=dict)
    output_regex_scripts: list[dict[str, Any]] = field(default_factory=list)
    text_replacements: list[dict[str, Any]] = field(default_factory=list)
    context_trace: dict[str, Any] = field(default_factory=dict)
    executed_stages: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PipelineResult:
    """脱库后的管线最终产物, 可安全跨越 Stage 1 -> Stage 2 事务边界。"""

    messages: tuple[PromptMessage, ...]
    sampling_params: dict[str, Any]
    processed_user_input: str
    hit_worldbook_ids: tuple[str, ...]
    hit_entry_ids: tuple[str, ...]
    active_mod_ids: tuple[str, ...]
    output_regex_scripts: tuple[dict[str, Any], ...]
    text_replacements: tuple[dict[str, Any], ...]
    context_trace: dict[str, Any]


class PromptStage(Protocol):
    """可插拔叙事管线步骤协议。"""

    name: str

    async def execute(self, ctx: PipelineContext) -> None: ...


def _extract_patch_text(item: Any) -> str:
    """从 Mod 补丁对象/字典/字符串中提取有效提示词正文。"""
    if isinstance(item, str):
        return item.strip()
    if isinstance(item, Mapping):
        return str(item.get("content", "")).strip()
    return str(getattr(item, "content", "")).strip()


def _build_control_directive(variables: Mapping[str, ControlVariableValue]) -> str:
    """将 38 项主控参数提炼为简洁可读的叙事约束指令块。"""
    forbidden = str(variables.get("forbidden_phrases", "")).strip()
    style = variables.get("writing_style")
    perspective = variables.get("narrative_perspective")
    pacing = variables.get("pacing_speed")
    reasoning = variables.get("reasoning_depth")
    dialogue = variables.get("dialogue_density")
    sensory = variables.get("sensory_detail_level")
    tension = variables.get("emotional_tension")
    min_chars = variables.get("min_output_chars")
    max_chars = variables.get("max_output_chars")
    lines = [
        "[主控叙事参数]",
        f"- 文风={style}, 视角={perspective}, 节奏={pacing}, 推理深度={reasoning}",
        (
            f"- 对白密度={dialogue}, 感官描写={sensory}, "
            f"情感张力={tension}, 建议篇幅={min_chars}-{max_chars}字"
        ),
    ]
    if variables.get("respect_user_agency"):
        lines.append("- 玩家主权铁律: 严禁替玩家扮演发言或擅自决定玩家行动。")
    if variables.get("character_ooc_guard"):
        lines.append("- 角色防 OOC: 严格保持角色人设语气与动机一致。")
    if forbidden:
        lines.append(f"- 禁用词表: {forbidden}")
    return "\n".join(lines)


class ControlVariablesStage:
    """步骤 1: 合并 38 项默认主控变量、Mod 默认变量与会话自定义覆写。"""

    name: str = "control_variables"

    async def execute(self, ctx: PipelineContext) -> None:
        session_vars = ctx.control_panel.variables_json if ctx.control_panel is not None else {}
        ctx.control_variables = merge_control_variables(ctx.mod_default_variables, session_vars)
        if ctx.control_panel is not None:
            ctx.text_replacements = [
                dict(item)
                for item in (ctx.control_panel.text_replacements_json or ())
                if isinstance(item, Mapping)
            ]


class WorldBookRecallStage:
    """步骤 2: 召回单轨世界书并按 ``before_char/after_char/at_depth`` 归类。"""

    name: str = "worldbook_recall"

    async def execute(self, ctx: PipelineContext) -> None:
        mounted_ids: list[uuid.UUID] = []
        for raw_id in ctx.session.mounted_worldbook_ids or ():
            try:
                mounted_ids.append(uuid.UUID(str(raw_id)))
            except ValueError:
                continue
        recent_texts = [
            msg.content for msg in ctx.history_messages[-_MAX_SCAN_HISTORY:] if msg.content
        ]
        recent_texts.append(ctx.raw_user_input)

        recall = await ctx.deps.recall_worldbooks(
            ctx.db,
            user_id=ctx.user_id,
            character_id=ctx.character.id,
            mounted_worldbook_ids=mounted_ids,
            recent_texts=recent_texts,
            query_embedding=None,
            token_budget=None,
        )
        raw_wb_ids = getattr(recall, "hit_worldbook_ids", ()) or ()
        raw_entry_ids = getattr(recall, "hit_entry_ids", ()) or ()
        ctx.hit_worldbook_ids = [str(wid) for wid in raw_wb_ids]
        ctx.hit_entry_ids = [str(eid) for eid in raw_entry_ids]
        ctx.worldbook_truncated_count = int(getattr(recall, "truncated_count", 0) or 0)
        ctx.worldbook_degraded_semantic = bool(getattr(recall, "degraded_semantic", False))
        ctx.worldbook_degrade_reason = str(getattr(recall, "degrade_reason", "") or "")

        for hit in getattr(recall, "hits", ()) or ():
            content = str(getattr(hit, "content", "") or "").strip()
            if not content:
                continue
            position = str(getattr(hit, "position", "before_char") or "before_char")
            if position in ("after_char", "after_an"):
                ctx.worldbook_after_char.append(content)
            elif position == "at_depth":
                depth = int(getattr(hit, "depth", 4) or 4)
                ctx.worldbook_at_depth.append((depth, content))
            else:
                ctx.worldbook_before_char.append(content)


class ModInjectionStage:
    """步骤 3: 采集用户激活 Mod 的多锚点补丁、正则脚本与默认主控变量。"""

    name: str = "mod_injection"

    async def execute(self, ctx: PipelineContext) -> None:
        summary = await ctx.deps.get_active_mod_patches(ctx.db, ctx.user_id)
        ctx.active_mod_ids = [str(mid) for mid in (getattr(summary, "active_mod_ids", ()) or ())]
        raw_patches = getattr(summary, "patches_by_anchor", {}) or {}
        if isinstance(raw_patches, Mapping):
            for anchor, items in raw_patches.items():
                texts = [t for it in items if (t := _extract_patch_text(it))]
                if texts:
                    ctx.mod_patches_by_anchor.setdefault(str(anchor), []).extend(texts)

        for rule in getattr(summary, "regex_rules", ()) or ():
            if isinstance(rule, Mapping):
                ctx.mod_regex_rules.append(normalize_regex_script(rule))

        raw_defaults = getattr(summary, "default_variables", {}) or {}
        if isinstance(raw_defaults, Mapping) and raw_defaults:
            ctx.mod_default_variables = dict(raw_defaults)
            session_vars = ctx.control_panel.variables_json if ctx.control_panel is not None else {}
            ctx.control_variables = merge_control_variables(ctx.mod_default_variables, session_vars)


class NarrativeStateStage:
    """步骤 4: 将 6-Tab 叙事状态机序列化为紧凑摘要并附加 ``<narrative_delta>`` 协议。"""

    name: str = "narrative_state"

    async def execute(self, ctx: PipelineContext) -> None:
        sync_enabled = bool(ctx.control_variables.get("state_sync_enabled", True))
        raw_interval = ctx.control_variables.get("state_sync_interval", 1)
        interval = max(1, int(raw_interval)) if isinstance(raw_interval, (int, float)) else 1
        turn_count = ctx.narrative_state.turn_count if ctx.narrative_state is not None else 0
        include_protocol = sync_enabled and ((turn_count + 1) % interval == 0)
        ctx.narrative_state_prompt = serialize_narrative_state_prompt(
            ctx.narrative_state,
            include_delta_protocol=include_protocol,
        )


class InputRegexStage:
    """步骤 5: 对用户输入依次执行输入侧安全正则脚本与会话词表替换。"""

    name: str = "input_regex"

    async def execute(self, ctx: PipelineContext) -> None:
        preset_scripts: list[dict[str, Any]] = []
        if ctx.preset is not None:
            preset_scripts = [
                normalize_regex_script(item)
                for item in (ctx.preset.regex_scripts_json or ())
                if isinstance(item, Mapping)
            ]
        combined_scripts = [*preset_scripts, *ctx.mod_regex_rules]
        ctx.output_regex_scripts = combined_scripts

        text = ctx.deps.apply_safe_regex_scripts(
            ctx.raw_user_input,
            combined_scripts,
            stage="input",
        )
        ctx.processed_user_input = apply_text_replacements(
            text,
            ctx.text_replacements,
            stage="input",
        )


class TavernAssembleStage:
    """步骤 6: 调用酒馆预设装配器生成有序消息列表并汇集 ``context_trace``。"""

    name: str = "tavern_assemble"

    async def execute(self, ctx: PipelineContext) -> None:
        user_name = ctx.control_panel.user_name if ctx.control_panel is not None else "旅人"
        user_persona = ctx.control_panel.user_persona if ctx.control_panel is not None else ""
        custom_prompt = ctx.control_panel.custom_prompt if ctx.control_panel is not None else ""

        memory_blocks: list[str] = []
        if ctx.control_panel is not None:
            raw_blocks = [
                b
                for b in (ctx.control_panel.memory_blocks_json or ())
                if isinstance(b, Mapping)
                and b.get("enabled", True)
                and str(b.get("content", "")).strip()
            ]
            raw_blocks.sort(key=lambda item: int(item.get("priority", 100)))
            memory_blocks = [str(b["content"]).strip() for b in raw_blocks]

        history_msgs = tuple(
            PromptMessage(role=m.role, content=m.content)
            for m in ctx.history_messages
            if m.content and m.status != "failed"
        )
        payload = TavernAssemblePayload(
            char_name=ctx.character.name,
            user_name=user_name,
            description=ctx.character.description,
            personality=ctx.character.personality,
            scenario=ctx.character.scenario,
            example_dialogues=ctx.character.example_dialogues,
            system_prompt=ctx.character.system_prompt,
            post_history_instructions=ctx.character.post_history_instructions,
            user_persona=user_persona,
            custom_prompt=custom_prompt,
            control_directive=_build_control_directive(ctx.control_variables),
            narrative_state_prompt=ctx.narrative_state_prompt,
            memory_blocks=tuple(memory_blocks),
            worldbook_before_char=tuple(ctx.worldbook_before_char),
            worldbook_after_char=tuple(ctx.worldbook_after_char),
            worldbook_at_depth=tuple(ctx.worldbook_at_depth),
            mod_patches_by_anchor={k: tuple(v) for k, v in ctx.mod_patches_by_anchor.items()},
            history_messages=history_msgs,
            user_input=ctx.processed_user_input or ctx.raw_user_input,
            control_variables=dict(ctx.control_variables),
        )
        raw_bundle = ctx.deps.assemble_tavern_prompt(
            ctx.preset,
            payload,
            extra_regex_scripts=ctx.mod_regex_rules,
            max_context_tokens=ctx.max_context_tokens,
        )
        bundle = normalize_assembled_result(raw_bundle)
        ctx.assembled_messages = list(bundle.messages)
        ctx.sampling_params = dict(bundle.sampling_params)
        ctx.context_trace = {
            "stages": [*ctx.executed_stages, self.name],
            "hit_worldbook_ids": list(ctx.hit_worldbook_ids),
            "hit_entry_ids": list(ctx.hit_entry_ids),
            "worldbook_truncated_count": ctx.worldbook_truncated_count,
            "degraded_semantic": ctx.worldbook_degraded_semantic,
            "degrade_reason": ctx.worldbook_degrade_reason,
            "active_mod_ids": list(ctx.active_mod_ids),
            "preset_id": str(ctx.preset.id) if ctx.preset is not None else None,
            "message_count": len(ctx.assembled_messages),
            "assembler_trace": dict(bundle.context_trace),
        }


DEFAULT_PIPELINE_STAGES: Final[tuple[PromptStage, ...]] = (
    ControlVariablesStage(),
    WorldBookRecallStage(),
    ModInjectionStage(),
    NarrativeStateStage(),
    InputRegexStage(),
    TavernAssembleStage(),
)


async def run_prompt_pipeline(
    ctx: PipelineContext,
    *,
    stages: Sequence[PromptStage] | None = None,
) -> PipelineResult:
    """按序执行全部叙事管线步骤并返回完全脱库的 ``PipelineResult``。"""
    active_stages = stages if stages is not None else DEFAULT_PIPELINE_STAGES
    for stage in active_stages:
        await stage.execute(ctx)
        ctx.executed_stages.append(stage.name)

    return PipelineResult(
        messages=tuple(ctx.assembled_messages),
        sampling_params=dict(ctx.sampling_params),
        processed_user_input=ctx.processed_user_input or ctx.raw_user_input,
        hit_worldbook_ids=tuple(ctx.hit_worldbook_ids),
        hit_entry_ids=tuple(ctx.hit_entry_ids),
        active_mod_ids=tuple(ctx.active_mod_ids),
        output_regex_scripts=tuple(ctx.output_regex_scripts),
        text_replacements=tuple(ctx.text_replacements),
        context_trace=dict(ctx.context_trace),
    )


def apply_output_post_processing(
    text: str,
    *,
    regex_scripts: Sequence[Mapping[str, Any]],
    text_replacements: Sequence[Mapping[str, Any]],
    regex_applier: SafeRegexApplier,
) -> str:
    """在 Stage 3 落盘前对最终可见正文执行输出侧受控正则与词表替换。"""
    processed = regex_applier(text, regex_scripts, stage="output")
    return apply_text_replacements(processed, text_replacements, stage="output")


__all__ = [
    "DEFAULT_PIPELINE_STAGES",
    "ActiveModPatchSnapshot",
    "AssembledPromptResult",
    "ControlVariablesStage",
    "InputRegexStage",
    "ModInjectionStage",
    "ModPatchLoader",
    "NarrativeStateStage",
    "PipelineContext",
    "PipelineDependencies",
    "PipelineResult",
    "PromptAssembler",
    "PromptMessage",
    "PromptStage",
    "SafeRegexApplier",
    "TavernAssemblePayload",
    "TavernAssembleStage",
    "WorldBookRecallSnapshot",
    "WorldBookRecallStage",
    "WorldBookRecaller",
    "apply_output_post_processing",
    "apply_text_replacements",
    "build_default_pipeline_dependencies",
    "run_prompt_pipeline",
]
