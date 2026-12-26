"""酒馆确定性模块化提示词装配器 (宏观编排、世界书深度注入、Mod 补丁与历史预算裁剪)。

纯内存无副作用流水线: 接收 ``TavernPreset`` 与 ``TavernContextInput``, 完成单遍宏展开、
输入阶段受控正则处理、模块化槽位编排、深度注入以及按 ``max_context_tokens`` 从最早历史
向最近历史的确定性裁剪, 输出可直接送入多协议 LLM 网关的 ``AssembledPromptBundle``。

Usage:
    from app.services.tavern.pipeline_assembler import (
        AssembledPromptBundle,
        TavernContextInput,
        assemble_tavern_prompt,
    )
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Final, Literal, cast

from pydantic import BaseModel, Field

from app.models.tavern import TavernPreset
from app.schemas.llm import LLMMessage, LLMMessageRole
from app.services.tavern.macro_engine import expand_macros
from app.services.tavern.safe_regex import apply_safe_regex_scripts

_MESSAGE_OVERHEAD_TOKENS: Final[int] = 4
_CHAT_HISTORY_MARKER: Final[str] = "chatHistory"
_VALID_ROLES: Final[frozenset[str]] = frozenset({"system", "user", "assistant"})

_DEFAULT_PRE_SLOTS: Final[tuple[str, ...]] = (
    "main",
    "charSystemPrompt",
    "worldInfoBefore",
    "personaDescription",
    "charDescription",
    "charPersonality",
    "scenario",
    "worldInfoAfter",
    "memoryBlocks",
    "narrativeSummary",
    "dialogueExamples",
)
_DEFAULT_POST_SLOTS: Final[tuple[str, ...]] = (
    "customPrompt",
    "postHistoryInstructions",
)
_DEFAULT_SLOT_ORDER: Final[tuple[str, ...]] = (
    *_DEFAULT_PRE_SLOTS,
    _CHAT_HISTORY_MARKER,
    *_DEFAULT_POST_SLOTS,
)


class TavernContextInput(BaseModel):
    """酒馆提示词装配器输入上下文契约。"""

    char_name: str
    user_name: str
    user_persona: str = ""
    character_description: str = ""
    character_personality: str = ""
    character_scenario: str = ""
    character_system_prompt: str = ""
    post_history_instructions: str = ""
    example_dialogues: str = ""
    custom_prompt: str = ""
    variables: dict[str, Any] = Field(default_factory=dict)
    memory_blocks: list[str] = Field(default_factory=list)
    narrative_summary: str = ""
    worldbook_before_char: list[str] = Field(default_factory=list)
    worldbook_after_char: list[str] = Field(default_factory=list)
    worldbook_at_depth: list[tuple[int, str]] = Field(default_factory=list)
    mod_patches: dict[str, list[str]] = Field(default_factory=dict)
    history_messages: list[tuple[Literal["user", "assistant"], str]] = Field(default_factory=list)
    current_user_input: str = ""


class AssembledPromptBundle(BaseModel):
    """酒馆提示词装配器确定性输出结果包。"""

    messages: list[LLMMessage]
    sampling_params: dict[str, Any]
    output_regex_scripts: list[dict[str, Any]]
    estimated_prompt_tokens: int
    applied_preset_id: str | None


def estimate_text_tokens(text: str) -> int:
    """中英混合友好的确定性 Token 近似估算器 (不依赖外部网络下载词表)。"""
    if not text:
        return 0
    cjk_count = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    other_count = len(text) - cjk_count
    return max(1, cjk_count + (other_count + 3) // 4)


def _estimate_message_tokens(msg: LLMMessage) -> int:
    """计算单条消息的近似 Token 占用 (含角色元信息开销)。"""
    return estimate_text_tokens(msg.content) + _MESSAGE_OVERHEAD_TOKENS


def _render_text(text: str, ctx: TavernContextInput) -> str:
    """使用上下文参数对单段文本执行单遍安全酒馆宏展开。"""
    return expand_macros(
        text,
        char_name=ctx.char_name,
        user_name=ctx.user_name,
        user_persona=ctx.user_persona,
        character_description=ctx.character_description,
        character_personality=ctx.character_personality,
        character_scenario=ctx.character_scenario,
        variables=ctx.variables,
    )


def _normalize_role(raw_role: object) -> LLMMessageRole:
    """规范化消息角色字段, 未知值安全回落为 ``system``。"""
    if isinstance(raw_role, str) and raw_role in _VALID_ROLES:
        return cast(LLMMessageRole, raw_role)
    return "system"


def _resolve_dynamic_slot_texts(
    slot_id: str,
    ctx: TavernContextInput,
    formatting: dict[str, Any],
) -> list[str]:
    """根据内置动态槽位标识提取对应的上下文文本块列表。"""
    wi_format = str(formatting.get("wi_format") or "{0}")

    if slot_id == "charSystemPrompt":
        return [ctx.character_system_prompt] if ctx.character_system_prompt.strip() else []
    if slot_id == "worldInfoBefore":
        entries = [item for item in ctx.worldbook_before_char if item.strip()]
        entries.extend(item for item in ctx.mod_patches.get("before_char", []) if item.strip())
        if not entries:
            return []
        joined = "\n".join(entries)
        return [wi_format.replace("{0}", joined) if "{0}" in wi_format else joined]
    if slot_id == "personaDescription":
        return [f"[用户人设]\n{ctx.user_persona}"] if ctx.user_persona.strip() else []
    if slot_id == "charDescription":
        return [ctx.character_description] if ctx.character_description.strip() else []
    if slot_id == "charPersonality":
        return [ctx.character_personality] if ctx.character_personality.strip() else []
    if slot_id == "scenario":
        return [ctx.character_scenario] if ctx.character_scenario.strip() else []
    if slot_id == "worldInfoAfter":
        entries = [item for item in ctx.worldbook_after_char if item.strip()]
        entries.extend(item for item in ctx.mod_patches.get("after_char", []) if item.strip())
        if not entries:
            return []
        joined = "\n".join(entries)
        return [wi_format.replace("{0}", joined) if "{0}" in wi_format else joined]
    if slot_id == "memoryBlocks":
        blocks = [item.strip() for item in ctx.memory_blocks if item.strip()]
        return ["[长期记忆]\n" + "\n".join(blocks)] if blocks else []
    if slot_id == "narrativeSummary":
        return [f"[叙事状态摘要]\n{ctx.narrative_summary}"] if ctx.narrative_summary.strip() else []
    if slot_id == "dialogueExamples":
        return [ctx.example_dialogues] if ctx.example_dialogues.strip() else []
    if slot_id == "customPrompt":
        return [ctx.custom_prompt] if ctx.custom_prompt.strip() else []
    if slot_id in {"postHistoryInstructions", "jailbreak"}:
        parts = [ctx.post_history_instructions] if ctx.post_history_instructions.strip() else []
        parts.extend(item for item in ctx.mod_patches.get("post_history", []) if item.strip())
        return parts
    return []


def _collect_ordered_slots(
    preset: TavernPreset | None,
) -> tuple[list[str], dict[str, dict[str, Any]], set[str]]:
    """解析槽位编排顺序、槽位定义字典及显式禁用集合。"""
    prompts_by_id: dict[str, dict[str, Any]] = {}
    if preset is not None:
        for entry in preset.prompts_json or []:
            if isinstance(entry, dict):
                ident = str(entry.get("identifier") or "").strip()
                if ident:
                    prompts_by_id[ident] = entry

    explicit_disabled: set[str] = set()
    ordered: list[str] = []
    seen: set[str] = set()

    raw_order = list(preset.prompt_order_json or []) if preset is not None else []
    if raw_order:
        for item in raw_order:
            if not isinstance(item, dict):
                continue
            ident = str(item.get("identifier") or "").strip()
            if not ident:
                continue
            if not bool(item.get("enabled", True)):
                explicit_disabled.add(ident)
                continue
            if ident not in seen:
                ordered.append(ident)
                seen.add(ident)
    else:
        for ident in _DEFAULT_SLOT_ORDER:
            ordered.append(ident)
            seen.add(ident)
        for ident, slot_def in prompts_by_id.items():
            if (
                ident not in seen
                and bool(slot_def.get("enabled", True))
                and slot_def.get("injection_depth") is None
            ):
                insert_idx = (
                    ordered.index(_CHAT_HISTORY_MARKER)
                    if _CHAT_HISTORY_MARKER in ordered
                    else len(ordered)
                )
                ordered.insert(insert_idx, ident)
                seen.add(ident)

    if _CHAT_HISTORY_MARKER not in seen:
        ordered.append(_CHAT_HISTORY_MARKER)
        seen.add(_CHAT_HISTORY_MARKER)

    history_pos = ordered.index(_CHAT_HISTORY_MARKER)
    missing_pre = [
        ident
        for ident in _DEFAULT_PRE_SLOTS
        if ident not in seen and ident not in explicit_disabled
    ]
    ordered = [*ordered[:history_pos], *missing_pre, *ordered[history_pos:]]
    seen.update(missing_pre)

    missing_post = [
        ident
        for ident in _DEFAULT_POST_SLOTS
        if ident not in seen and ident not in explicit_disabled
    ]
    ordered.extend(missing_post)
    return ordered, prompts_by_id, explicit_disabled


def _build_slot_messages(
    slot_id: str,
    prompts_by_id: dict[str, dict[str, Any]],
    ctx: TavernContextInput,
    formatting: dict[str, Any],
    consumed_mod_keys: set[str],
) -> list[LLMMessage]:
    """将单个槽位展开为 0 或多条标准化 ``LLMMessage``。"""
    results: list[LLMMessage] = []
    slot_def = prompts_by_id.get(slot_id)
    role: LLMMessageRole = _normalize_role(slot_def.get("role") if slot_def else "system")

    if slot_def is not None and bool(slot_def.get("enabled", True)):
        raw_content = str(slot_def.get("content") or "")
        if raw_content.strip() and not bool(slot_def.get("marker", False)):
            rendered = _render_text(raw_content, ctx).strip()
            if rendered:
                results.append(LLMMessage(role=role, content=rendered))

    for dynamic_text in _resolve_dynamic_slot_texts(slot_id, ctx, formatting):
        rendered = _render_text(dynamic_text, ctx).strip()
        if rendered:
            results.append(LLMMessage(role=role, content=rendered))

    if slot_id in ctx.mod_patches:
        consumed_mod_keys.add(slot_id)
        for patch_text in ctx.mod_patches[slot_id]:
            rendered = _render_text(patch_text, ctx).strip()
            if rendered:
                results.append(LLMMessage(role="system", content=rendered))

    return results


def _trim_history_to_budget(
    history_messages: Sequence[LLMMessage],
    budget_tokens: int,
) -> list[LLMMessage]:
    """按 Token 预算从最早历史裁剪, 优先保留最近对话轮次。"""
    if budget_tokens <= 0 or not history_messages:
        return []

    kept_reversed: list[LLMMessage] = []
    used = 0
    for msg in reversed(history_messages):
        cost = _estimate_message_tokens(msg)
        if used + cost > budget_tokens:
            break
        kept_reversed.append(msg)
        used += cost
    kept_reversed.reverse()
    return kept_reversed


def _apply_depth_injections(
    conversation: list[LLMMessage],
    depth_entries: Sequence[tuple[int, LLMMessage]],
) -> list[LLMMessage]:
    """将按历史倒数深度声明的注入消息稳定插入对话流。"""
    if not depth_entries:
        return conversation

    output = list(conversation)
    # 按深度降序插入 (距尾部越远越先插), 避免后续偏移错位
    indexed = sorted(
        enumerate(depth_entries),
        key=lambda pair: (-max(0, pair[1][0]), pair[0]),
    )
    for _orig_idx, (depth, message) in indexed:
        clamped_depth = max(0, depth)
        insert_pos = max(0, len(output) - clamped_depth)
        output.insert(insert_pos, message)
    return output


def assemble_tavern_prompt(
    preset: TavernPreset | None,
    ctx: TavernContextInput,
    *,
    extra_regex_scripts: Sequence[dict[str, Any]] | None = None,
    max_context_tokens: int = 32768,
) -> AssembledPromptBundle:
    """装配酒馆模块化提示词、世界书与 Mod 补丁并执行历史 Token 预算裁剪。"""
    all_scripts: list[dict[str, Any]] = []
    if preset is not None and preset.regex_scripts_json:
        all_scripts.extend(item for item in preset.regex_scripts_json if isinstance(item, dict))
    if extra_regex_scripts:
        all_scripts.extend(item for item in extra_regex_scripts if isinstance(item, dict))

    output_regex_scripts = [
        item
        for item in all_scripts
        if bool(item.get("enabled", True))
        and str(item.get("stage", "output")).strip().lower() in {"output", "both"}
    ]

    formatting = dict(preset.formatting_json or {}) if preset is not None else {}
    ordered_slots, prompts_by_id, explicit_disabled = _collect_ordered_slots(preset)
    history_idx = ordered_slots.index(_CHAT_HISTORY_MARKER)
    pre_slot_ids = ordered_slots[:history_idx]
    post_slot_ids = ordered_slots[history_idx + 1 :]

    consumed_mod_keys: set[str] = {"before_char", "after_char", "post_history"}
    pre_messages: list[LLMMessage] = []
    for slot_id in pre_slot_ids:
        pre_messages.extend(
            _build_slot_messages(slot_id, prompts_by_id, ctx, formatting, consumed_mod_keys)
        )

    post_messages: list[LLMMessage] = []
    for slot_id in post_slot_ids:
        post_messages.extend(
            _build_slot_messages(slot_id, prompts_by_id, ctx, formatting, consumed_mod_keys)
        )

    # 未命中显式槽位名的 Mod 补丁统一挂接在历史对话前, 防止补丁静默丢失
    for mod_key, patch_list in ctx.mod_patches.items():
        if mod_key in consumed_mod_keys:
            continue
        for patch_text in patch_list:
            rendered = _render_text(patch_text, ctx).strip()
            if rendered:
                pre_messages.append(LLMMessage(role="system", content=rendered))

    depth_entries: list[tuple[int, LLMMessage]] = []
    for depth, wb_text in ctx.worldbook_at_depth:
        rendered = _render_text(wb_text, ctx).strip()
        if rendered:
            depth_entries.append((max(0, int(depth)), LLMMessage(role="system", content=rendered)))

    for slot_id, slot_def in prompts_by_id.items():
        raw_depth = slot_def.get("injection_depth")
        if (
            raw_depth is None
            or slot_id in explicit_disabled
            or not bool(slot_def.get("enabled", True))
            or bool(slot_def.get("marker", False))
        ):
            continue
        rendered = _render_text(str(slot_def.get("content") or ""), ctx).strip()
        if rendered:
            depth_entries.append(
                (
                    max(0, int(raw_depth)),
                    LLMMessage(role=_normalize_role(slot_def.get("role")), content=rendered),
                )
            )

    current_user_msg: LLMMessage | None = None
    if ctx.current_user_input.strip():
        expanded_input = _render_text(ctx.current_user_input, ctx)
        processed_input = apply_safe_regex_scripts(expanded_input, all_scripts, stage="input")
        if processed_input.strip():
            current_user_msg = LLMMessage(role="user", content=processed_input.strip())

    raw_history_msgs: list[LLMMessage] = []
    for hist_role, hist_content in ctx.history_messages:
        rendered_hist = _render_text(hist_content, ctx)
        if rendered_hist.strip():
            raw_history_msgs.append(LLMMessage(role=hist_role, content=rendered_hist))

    fixed_tokens = (
        sum(_estimate_message_tokens(msg) for msg in pre_messages)
        + sum(_estimate_message_tokens(msg) for msg in post_messages)
        + sum(_estimate_message_tokens(msg) for _, msg in depth_entries)
        + (_estimate_message_tokens(current_user_msg) if current_user_msg is not None else 0)
    )
    history_budget = max(0, int(max_context_tokens) - fixed_tokens)
    kept_history = _trim_history_to_budget(raw_history_msgs, history_budget)

    conversation = list(kept_history)
    if current_user_msg is not None:
        conversation.append(current_user_msg)
    conversation_with_depth = _apply_depth_injections(conversation, depth_entries)

    final_messages = [*pre_messages, *conversation_with_depth, *post_messages]
    estimated_total = sum(_estimate_message_tokens(msg) for msg in final_messages)
    sampling_params = dict(preset.sampling_params_json or {}) if preset is not None else {}

    return AssembledPromptBundle(
        messages=final_messages,
        sampling_params=sampling_params,
        output_regex_scripts=output_regex_scripts,
        estimated_prompt_tokens=estimated_total,
        applied_preset_id=str(preset.id) if preset is not None else None,
    )


__all__ = [
    "AssembledPromptBundle",
    "TavernContextInput",
    "assemble_tavern_prompt",
    "estimate_text_tokens",
]
