"""38 项主控变量默认值、规整函数与 6-Tab 纯语义文本净化工具。

提供对话主控台 38 项标准变量的默认基线、多层安全合并与类型规整,
以及面向 6-Tab 叙事状态机的纯语义净化与初始状态构造能力。

Usage:
    from app.services.chat.narrative_defaults import (
        DEFAULT_CONTROL_VARIABLES,
        build_default_narrative_state_payloads,
        merge_control_variables,
        sanitize_semantic_text,
    )
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from typing import Any, Final, TypeGuard

from pydantic import BaseModel, ValidationError

from app.schemas.chat import (
    ControlVariableValue,
    ProtagonistState,
    RelationshipItem,
    TimeLocationState,
)

logger = logging.getLogger(__name__)

_HTML_TAG_RE: Final[re.Pattern[str]] = re.compile(r"<[^>]+>")
_CSS_ATTR_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:class|className|style)\s*=\s*(?:\"[^\"]*\"|'[^']*')",
    re.IGNORECASE,
)
_TW_CLASS_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:bg|text|border|px|py|mx|my|flex|grid|rounded|shadow|gap|w|h|p|m)-[a-z0-9/\[\]-]+\b"
)

# 38 项具名主控变量基线配置 (文风/视角/节奏/对话密度/描写粒度/状态机/情感/推理/篇幅/禁词)
DEFAULT_CONTROL_VARIABLES: Final[dict[str, ControlVariableValue]] = {
    "writing_style": "cinematic",
    "narrative_perspective": "second_person",
    "tense_style": "present",
    "language_register": "modern_literary",
    "metaphor_density": 50,
    "sensory_detail_level": 70,
    "pacing_speed": "balanced",
    "dialogue_density": 60,
    "action_description_level": 65,
    "inner_monologue_level": 55,
    "min_output_chars": 240,
    "max_output_chars": 1200,
    "emotional_tension": 60,
    "conflict_intensity": 50,
    "romance_subtlety": 70,
    "humor_level": 25,
    "suspense_level": 50,
    "plot_twist_frequency": "low",
    "character_ooc_guard": True,
    "respect_user_agency": True,
    "proactive_npc_initiative": 60,
    "npc_memory_persistence": 80,
    "allow_multi_npc_cast": True,
    "relationship_progression_rate": "natural",
    "world_logic_strictness": 80,
    "reasoning_depth": "medium",
    "foreshadowing_enabled": True,
    "environmental_reactivity": 70,
    "consequence_realism": 75,
    "time_progression_mode": "scene_driven",
    "state_sync_enabled": True,
    "state_sync_interval": 1,
    "track_inventory_changes": True,
    "track_quest_progress": True,
    "anti_repetition_strength": 80,
    "cliche_avoidance_level": 75,
    "forbidden_phrases": "",
    "ending_hook_style": "open_prompt",
}


def sanitize_semantic_text(value: str, *, max_len: int = 400) -> str:
    """净化 6-Tab 语义文本: 剥离 HTML 标签、内联样式与意外混入的 Tailwind 类名。"""
    cleaned = _TW_CLASS_RE.sub("", _HTML_TAG_RE.sub("", _CSS_ATTR_RE.sub("", value)))
    return " ".join(cleaned.split()).strip()[:max_len]


def is_plain_int(value: Any) -> TypeGuard[int]:
    """判断值是否为非布尔整型。"""
    return isinstance(value, int) and not isinstance(value, bool)


def coerce_control_value(
    key: str,
    raw: Any,
    default_val: ControlVariableValue | None,
) -> ControlVariableValue | None:
    """按基线类型安全规整单个主控变量值, 拒绝嵌套对象污染。"""
    if isinstance(default_val, bool):
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, str) and raw.lower() in ("true", "false"):
            return raw.lower() == "true"
        return None
    if isinstance(default_val, int):
        if is_plain_int(raw):
            return int(raw)
        return int(raw) if isinstance(raw, float) else None
    if isinstance(default_val, float):
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            return float(raw)
        return None
    if isinstance(default_val, str):
        return raw.strip()[:500] if isinstance(raw, str) else None
    if isinstance(raw, (bool, int, float)):
        return raw
    if isinstance(raw, str):
        return raw.strip()[:500]
    logger.debug("忽略非法主控变量类型: key=%s type=%s", key, type(raw).__name__)
    return None


def merge_control_variables(
    *layers: Mapping[str, Any] | None,
) -> dict[str, ControlVariableValue]:
    """按优先级依次合并 38 项默认变量与各层覆写 (后层覆盖前层)。"""
    merged: dict[str, ControlVariableValue] = dict(DEFAULT_CONTROL_VARIABLES)
    for layer in layers:
        if not layer:
            continue
        for key, raw_val in layer.items():
            clean_key = str(key).strip()
            if not clean_key:
                continue
            default_val = DEFAULT_CONTROL_VARIABLES.get(clean_key)
            coerced = coerce_control_value(clean_key, raw_val, default_val)
            if coerced is not None:
                merged[clean_key] = coerced
    return merged


def build_default_narrative_state_payloads(
    *,
    user_name: str = "旅人",
    character_name: str = "",
) -> dict[str, Any]:
    """构造新建会话时 6-Tab 叙事状态机的初始纯语义 JSON 载荷。"""
    protagonist = ProtagonistState(name=sanitize_semantic_text(user_name, max_len=80))
    rels: list[dict[str, Any]] = []
    if character_name.strip():
        rels.append(
            RelationshipItem(
                npc_id="primary_char",
                name=sanitize_semantic_text(character_name, max_len=120),
                affinity=0,
                stance="neutral",
                bond_label="初遇",
            ).model_dump(mode="json")
        )
    return {
        "time_location_json": TimeLocationState().model_dump(mode="json"),
        "protagonist_json": protagonist.model_dump(mode="json"),
        "relationships_json": rels,
        "inventory_json": [],
        "quests_json": [],
        "events_json": [],
    }


def clean_time_location(raw: Mapping[str, Any]) -> TimeLocationState:
    """净化并校验时空环境 Tab 字段。"""
    cleaned = {
        k: sanitize_semantic_text(v, max_len=200)
        for k, v in raw.items()
        if isinstance(v, str)
    }
    return TimeLocationState.model_validate(cleaned)


def clean_protagonist(raw: Mapping[str, Any]) -> ProtagonistState:
    """净化并校验主角状态 Tab 字段、数值上下界与 Buff 列表。"""
    data: dict[str, Any] = dict(raw)
    for k in ("name", "title", "mood", "status_summary"):
        if isinstance(data.get(k), str):
            data[k] = sanitize_semantic_text(data[k], max_len=400)
    for stat in ("health", "energy"):
        val = data.get(stat)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            data[stat] = max(0, min(100, int(val)))
    if isinstance(data.get("buffs"), list):
        data["buffs"] = [
            b
            for item in data["buffs"]
            if (b := sanitize_semantic_text(str(item), max_len=80))
        ]
    if isinstance(data.get("attributes"), dict):
        attrs: dict[str, int | float | str] = {}
        for k, v in data["attributes"].items():
            ck = sanitize_semantic_text(str(k), max_len=40)
            if not ck:
                continue
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                attrs[ck] = v
            elif isinstance(v, str):
                attrs[ck] = sanitize_semantic_text(v, max_len=80)
        data["attributes"] = attrs
    return ProtagonistState.model_validate(data)


def parse_models[M: BaseModel](
    model_cls: type[M],
    raw_list: list[dict[str, Any]] | None,
) -> list[M]:
    """容错反序列化列表条目为指定 Pydantic 模型集合。"""
    parsed: list[M] = []
    for item in raw_list or ():
        if isinstance(item, Mapping):
            try:
                parsed.append(model_cls.model_validate(item))
            except ValidationError:
                continue
    return parsed


__all__ = [
    "DEFAULT_CONTROL_VARIABLES",
    "build_default_narrative_state_payloads",
    "clean_protagonist",
    "clean_time_location",
    "coerce_control_value",
    "is_plain_int",
    "merge_control_variables",
    "parse_models",
    "sanitize_semantic_text",
]
