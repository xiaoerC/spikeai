"""6-Tab 叙事状态机合并器与流式 ``<narrative_delta>`` 剥离引擎。

负责:
- 提供 ``NarrativeDeltaFilter`` 流式有限状态机, 实时剥离跨 chunk 拆分的隐藏状态增量标签;
- 原子校验并合并 6-Tab 纯语义叙事状态, 彻底阻断 CSS/HTML 样式类污染;
- 将状态机序列化为面向 LLM 的紧凑结构化摘要与增量协议指令。

Usage:
    from app.services.chat.narrative_engine import (
        DEFAULT_CONTROL_VARIABLES,
        NarrativeDeltaFilter,
        merge_narrative_delta,
        serialize_narrative_state_prompt,
    )
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Final, cast

from app.models.chat import ChatNarrativeState
from app.schemas.chat import (
    InventoryItem,
    NarrativeStateData,
    ProtagonistState,
    QuestItem,
    QuestStatus,
    RelationshipItem,
    TimeLocationState,
    WorldEventItem,
)
from app.services.chat.narrative_defaults import (
    DEFAULT_CONTROL_VARIABLES,
    build_default_narrative_state_payloads,
    clean_protagonist,
    clean_time_location,
    is_plain_int,
    merge_control_variables,
    parse_models,
    sanitize_semantic_text,
)

logger = logging.getLogger(__name__)

DELTA_OPEN_TAG: Final[str] = "<narrative_delta>"
DELTA_CLOSE_TAG: Final[str] = "</narrative_delta>"
_OPEN_LOWER: Final[str] = DELTA_OPEN_TAG.lower()
_CLOSE_LOWER: Final[str] = DELTA_CLOSE_TAG.lower()

_JSON_FENCE_RE: Final[re.Pattern[str]] = re.compile(
    r"^\s*```(?:json)?\s*([\s\S]*?)\s*```\s*$",
    re.IGNORECASE,
)
_VALID_QUEST_STATUSES: Final[frozenset[str]] = frozenset(
    {"active", "completed", "failed", "paused"}
)


def _longest_suffix_prefix(text_lower: str, tag_lower: str) -> int:
    """计算 ``text_lower`` 尾部与 ``tag_lower`` 前缀的最大严格重叠长度。"""
    for length in range(min(len(text_lower), len(tag_lower) - 1), 0, -1):
        if text_lower.endswith(tag_lower[:length]):
            return length
    return 0


class NarrativeDeltaFilter:
    """流式 ``<narrative_delta>{...}</narrative_delta>`` 状态机过滤器。

    实时剥离任意跨 chunk 切分的隐藏状态增量块, 确保前端可见文本零原始 JSON 泄漏。
    """

    def __init__(self) -> None:
        self._in_tag: bool = False
        self._buffer: str = ""
        self._current_block: list[str] = []
        self._raw_blocks: list[str] = []

    def feed(self, chunk: str) -> str:
        """喂入上游增量文本并返回可安全展示给用户的可见文本片段。"""
        if not chunk:
            return ""
        self._buffer += chunk
        visible_parts: list[str] = []

        while self._buffer:
            lower_buf = self._buffer.lower()
            if not self._in_tag:
                open_idx = lower_buf.find(_OPEN_LOWER)
                if open_idx != -1:
                    if open_idx > 0:
                        visible_parts.append(self._buffer[:open_idx])
                    self._buffer = self._buffer[open_idx + len(DELTA_OPEN_TAG) :]
                    self._in_tag = True
                    self._current_block = []
                    continue
                overlap = _longest_suffix_prefix(lower_buf, _OPEN_LOWER)
                emit_end = len(self._buffer) - overlap
                if emit_end > 0:
                    visible_parts.append(self._buffer[:emit_end])
                self._buffer = self._buffer[emit_end:]
                break

            close_idx = lower_buf.find(_CLOSE_LOWER)
            if close_idx != -1:
                self._current_block.append(self._buffer[:close_idx])
                if raw_payload := "".join(self._current_block).strip():
                    self._raw_blocks.append(raw_payload)
                self._buffer = self._buffer[close_idx + len(DELTA_CLOSE_TAG) :]
                self._in_tag = False
                self._current_block = []
                continue
            overlap = _longest_suffix_prefix(lower_buf, _CLOSE_LOWER)
            consume_end = len(self._buffer) - overlap
            if consume_end > 0:
                self._current_block.append(self._buffer[:consume_end])
            self._buffer = self._buffer[consume_end:]
            break

        return "".join(visible_parts)

    def finalize(self) -> str:
        """流结束时收尾冲刷残余缓冲: 仅放行标签外普通文本, 绝不泄漏未闭合 JSON。"""
        if not self._in_tag:
            trailing = self._buffer
            self._buffer = ""
            return trailing
        if self._buffer:
            self._current_block.append(self._buffer)
            self._buffer = ""
        partial = "".join(self._current_block).strip()
        if partial.startswith("{") and partial.endswith("}"):
            self._raw_blocks.append(partial)
        self._current_block = []
        self._in_tag = False
        return ""

    @property
    def raw_delta_blocks(self) -> list[str]:
        """返回已提取的原始增量块文本副本。"""
        return list(self._raw_blocks)

    def extract_deltas(self) -> list[dict[str, Any]]:
        """安全解析全部提取出的增量 JSON 对象, 忽略格式异常块而不中断主流程。"""
        parsed: list[dict[str, Any]] = []
        for raw in self._raw_blocks:
            candidate = raw.strip()
            if fence := _JSON_FENCE_RE.match(candidate):
                candidate = fence.group(1).strip()
            try:
                loaded: Any = json.loads(candidate)
            except json.JSONDecodeError as exc:
                logger.warning("忽略格式非法的 narrative_delta JSON 块: err=%s", exc)
                continue
            if isinstance(loaded, dict):
                parsed.append(loaded)
        return parsed


def to_narrative_state_data(state: ChatNarrativeState) -> NarrativeStateData:
    """将 ORM ``ChatNarrativeState`` 转换为强类型 6-Tab 纯语义响应模型。"""
    return NarrativeStateData(
        session_id=state.session_id,
        branch_id=state.branch_id,
        turn_count=state.turn_count,
        time_location=clean_time_location(state.time_location_json or {}),
        protagonist=clean_protagonist(state.protagonist_json or {}),
        relationships=parse_models(RelationshipItem, state.relationships_json),
        inventory=parse_models(InventoryItem, state.inventory_json),
        quests=parse_models(QuestItem, state.quests_json),
        events=parse_models(WorldEventItem, state.events_json),
        version=state.version,
        updated_at=state.updated_at or datetime.now(UTC),
    )


def _merge_protagonist(
    existing: Mapping[str, Any],
    raw_p: Mapping[str, Any],
) -> tuple[dict[str, Any], bool]:
    merged = dict(existing)
    buffs = list(merged.get("buffs", [])) if isinstance(merged.get("buffs"), list) else []
    changed = False
    for key in ("name", "title", "mood", "status_summary"):
        if isinstance(raw_p.get(key), str) and raw_p[key].strip():
            merged[key] = sanitize_semantic_text(raw_p[key], max_len=400)
            changed = True
    for stat in ("health", "energy"):
        delta_key = f"{stat}_delta"
        if is_plain_int(raw_p.get(delta_key)):
            cur = int(merged.get(stat, 100))
            merged[stat] = max(0, min(100, cur + int(raw_p[delta_key])))
            changed = True
        elif is_plain_int(raw_p.get(stat)):
            merged[stat] = max(0, min(100, int(raw_p[stat])))
            changed = True
    if isinstance(raw_p.get("attributes"), Mapping):
        attrs = dict(merged.get("attributes", {}))
        attrs.update(raw_p["attributes"])
        merged["attributes"] = attrs
        changed = True
    if isinstance(raw_p.get("buffs"), list):
        buffs = [str(x) for x in raw_p["buffs"]]
        changed = True
    add_buffs = raw_p.get("add_buffs")
    if isinstance(add_buffs, list):
        for add_b in add_buffs:
            cb = sanitize_semantic_text(str(add_b), max_len=80)
            if cb and cb not in buffs:
                buffs.append(cb)
                changed = True
    if isinstance(raw_p.get("remove_buffs"), list):
        rm_set = {sanitize_semantic_text(str(b), max_len=80) for b in raw_p["remove_buffs"]}
        new_buffs = [b for b in buffs if b not in rm_set]
        if len(new_buffs) != len(buffs):
            buffs, changed = new_buffs, True
    merged["buffs"] = buffs
    return clean_protagonist(merged).model_dump(mode="json"), changed


def _merge_relationships(
    existing: list[dict[str, Any]],
    patches: list[Any],
) -> tuple[list[dict[str, Any]], bool]:
    items = parse_models(RelationshipItem, existing)
    changed = False
    for raw in patches:
        if not isinstance(raw, Mapping):
            continue
        npc_id = sanitize_semantic_text(str(raw.get("npc_id") or ""), max_len=80)
        name = sanitize_semantic_text(str(raw.get("name") or ""), max_len=120)
        if not npc_id and not name:
            continue
        npc_id = npc_id or name.lower().replace(" ", "_")[:80]
        target = next(
            (it for it in items if it.npc_id == npc_id or (name and it.name == name)),
            None,
        )
        if target is None:
            aff = int(raw.get("affinity", raw.get("affinity_delta", 0)))
            stance = sanitize_semantic_text(str(raw.get("stance", "neutral")), max_len=40)
            items.append(
                RelationshipItem(
                    npc_id=npc_id,
                    name=name or npc_id,
                    affinity=max(-100, min(100, aff)),
                    stance=stance or "neutral",
                    bond_label=sanitize_semantic_text(str(raw.get("bond_label", "")), max_len=80),
                    notes=sanitize_semantic_text(str(raw.get("notes", "")), max_len=400),
                )
            )
            changed = True
            continue
        if is_plain_int(raw.get("affinity_delta")):
            target.affinity = max(-100, min(100, target.affinity + int(raw["affinity_delta"])))
            changed = True
        elif is_plain_int(raw.get("affinity")):
            target.affinity = max(-100, min(100, int(raw["affinity"])))
            changed = True
        for fk, lim in (("name", 120), ("stance", 40), ("bond_label", 80), ("notes", 400)):
            if isinstance(raw.get(fk), str) and raw[fk].strip():
                setattr(target, fk, sanitize_semantic_text(raw[fk], max_len=lim))
                changed = True
    return [it.model_dump(mode="json") for it in items], changed


def _merge_inventory(
    existing: list[dict[str, Any]],
    patches: list[Any],
) -> tuple[list[dict[str, Any]], bool]:
    items = parse_models(InventoryItem, existing)
    changed = False
    for raw in patches:
        if not isinstance(raw, Mapping):
            continue
        item_id = sanitize_semantic_text(str(raw.get("item_id") or ""), max_len=80)
        name = sanitize_semantic_text(str(raw.get("name") or ""), max_len=120)
        if not item_id and not name:
            continue
        item_id = item_id or name.lower().replace(" ", "_")[:80]
        target = next(
            (it for it in items if it.item_id == item_id or (name and it.name == name)),
            None,
        )
        if raw.get("remove") is True:
            if target is not None:
                items.remove(target)
                changed = True
            continue
        if target is None:
            qty = max(0, int(raw.get("quantity", raw.get("quantity_delta", 1))))
            if qty > 0:
                cat = sanitize_semantic_text(str(raw.get("category", "item")), max_len=40)
                desc = sanitize_semantic_text(str(raw.get("description", "")), max_len=400)
                items.append(
                    InventoryItem(
                        item_id=item_id,
                        name=name or item_id,
                        category=cat or "item",
                        quantity=qty,
                        equipped=bool(raw.get("equipped", False)),
                        description=desc,
                    )
                )
                changed = True
            continue
        if is_plain_int(raw.get("quantity_delta")):
            target.quantity = max(0, target.quantity + int(raw["quantity_delta"]))
            changed = True
        elif is_plain_int(raw.get("quantity")):
            target.quantity = max(0, int(raw["quantity"]))
            changed = True
        if isinstance(raw.get("equipped"), bool):
            target.equipped, changed = raw["equipped"], True
        if isinstance(raw.get("description"), str) and raw["description"].strip():
            target.description = sanitize_semantic_text(raw["description"], max_len=400)
            changed = True
        if target.quantity <= 0:
            items.remove(target)
    return [it.model_dump(mode="json") for it in items], changed


def _merge_quests(
    existing: list[dict[str, Any]],
    patches: list[Any],
) -> tuple[list[dict[str, Any]], bool]:
    items = parse_models(QuestItem, existing)
    changed = False
    for raw in patches:
        if not isinstance(raw, Mapping):
            continue
        qid = sanitize_semantic_text(str(raw.get("quest_id") or ""), max_len=80)
        title = sanitize_semantic_text(str(raw.get("title") or ""), max_len=160)
        if not qid and not title:
            continue
        qid = qid or title.lower().replace(" ", "_")[:80]
        raw_st = str(raw.get("status", "active")).strip()
        st = cast(QuestStatus, raw_st if raw_st in _VALID_QUEST_STATUSES else "active")
        target = next(
            (it for it in items if it.quest_id == qid or (title and it.title == title)),
            None,
        )
        if target is None:
            items.append(
                QuestItem(
                    quest_id=qid,
                    title=title or qid,
                    status=st,
                    progress=sanitize_semantic_text(str(raw.get("progress", "")), max_len=200),
                    summary=sanitize_semantic_text(str(raw.get("summary", "")), max_len=400),
                )
            )
            changed = True
            continue
        if "status" in raw and raw_st in _VALID_QUEST_STATUSES:
            target.status, changed = st, True
        for fk, lim in (("title", 160), ("progress", 200), ("summary", 400)):
            if isinstance(raw.get(fk), str) and raw[fk].strip():
                setattr(target, fk, sanitize_semantic_text(raw[fk], max_len=lim))
                changed = True
    return [it.model_dump(mode="json") for it in items], changed


def _merge_events(
    existing: list[dict[str, Any]],
    patches: list[Any],
    *,
    default_turn: int,
) -> tuple[list[dict[str, Any]], bool]:
    items = parse_models(WorldEventItem, existing)
    changed = False
    for raw in patches:
        if not isinstance(raw, Mapping):
            continue
        title = sanitize_semantic_text(str(raw.get("title") or ""), max_len=160)
        eid = sanitize_semantic_text(str(raw.get("event_id") or ""), max_len=80)
        if not title and not eid:
            continue
        eid = eid or f"evt_{default_turn}_{len(items) + 1}"
        if any(it.event_id == eid or (title and it.title == title) for it in items):
            continue
        raw_turn = raw.get("turn_number")
        turn_num = int(raw_turn) if is_plain_int(raw_turn) and raw_turn >= 0 else default_turn
        items.append(
            WorldEventItem(
                event_id=eid,
                title=title or eid,
                turn_number=turn_num,
                impact=sanitize_semantic_text(str(raw.get("impact", "")), max_len=200),
                summary=sanitize_semantic_text(str(raw.get("summary", "")), max_len=400),
            )
        )
        changed = True
    return [it.model_dump(mode="json") for it in items], changed


def merge_narrative_delta(
    state: ChatNarrativeState,
    patch: Mapping[str, Any],
    *,
    branch_id: uuid.UUID | None = None,
) -> bool:
    """将 ``<narrative_delta>`` 增量补丁原子合并至 ``ChatNarrativeState`` 的 6 个 Tab。"""
    if not patch:
        return False
    changed = False
    if isinstance(raw_tl := patch.get("time_location"), Mapping):
        merged_tl = dict(state.time_location_json or {})
        for k, v in raw_tl.items():
            if isinstance(v, str) and v.strip():
                merged_tl[str(k)] = sanitize_semantic_text(v, max_len=200)
                changed = True
        state.time_location_json = clean_time_location(merged_tl).model_dump(mode="json")

    if isinstance(raw_p := patch.get("protagonist"), Mapping):
        new_p, p_changed = _merge_protagonist(state.protagonist_json or {}, raw_p)
        if p_changed:
            state.protagonist_json, changed = new_p, True
    if isinstance(raw_rels := patch.get("relationships"), list):
        new_rels, r_changed = _merge_relationships(state.relationships_json or [], raw_rels)
        if r_changed:
            state.relationships_json, changed = new_rels, True
    if isinstance(raw_inv := patch.get("inventory"), list):
        new_inv, i_changed = _merge_inventory(state.inventory_json or [], raw_inv)
        if i_changed:
            state.inventory_json, changed = new_inv, True
    if isinstance(raw_q := patch.get("quests"), list):
        new_q, q_changed = _merge_quests(state.quests_json or [], raw_q)
        if q_changed:
            state.quests_json, changed = new_q, True
    if isinstance(raw_ev := patch.get("events"), list):
        new_ev, e_changed = _merge_events(
            state.events_json or [],
            raw_ev,
            default_turn=state.turn_count,
        )
        if e_changed:
            state.events_json, changed = new_ev, True

    if changed:
        if branch_id is not None:
            state.branch_id = branch_id
        state.version += 1
        state.updated_at = datetime.now(UTC)
    return changed


def serialize_narrative_state_prompt(
    state: ChatNarrativeState | NarrativeStateData | None,
    *,
    include_delta_protocol: bool = True,
) -> str:
    """将 6-Tab 叙事状态序列化为面向 LLM 的紧凑结构化摘要与增量协议指令。"""
    if state is None:
        return ""
    data = to_narrative_state_data(state) if isinstance(state, ChatNarrativeState) else state
    lines: list[str] = [f"[叙事状态机快照 | 回合 #{data.turn_count}]"]
    tl = data.time_location
    tl_fields = (tl.era, tl.date_label, tl.time_of_day, tl.location, tl.weather)
    if tl_parts := [p for p in tl_fields if p]:
        lines.append(f"- 时空环境: {' / '.join(tl_parts)}")
    p = data.protagonist
    buffs = ", ".join(p.buffs) if p.buffs else "无"
    lines.append(
        f"- 主角({p.name or '旅人'}): 健康={p.health}, 精力={p.energy}, "
        f"情绪={p.mood or '平静'}, 状态=[{buffs}]"
    )
    if data.relationships:
        rel_str = "; ".join(
            f"{r.name}(好感:{r.affinity}, 立场:{r.stance})"
            for r in data.relationships[:8]
        )
        lines.append(f"- 关键人物关系: {rel_str}")
    if data.inventory:
        inv_str = "; ".join(f"{it.name}x{it.quantity}" for it in data.inventory[:10])
        lines.append(f"- 持有物品与线索: {inv_str}")
    if active_q := [q for q in data.quests if q.status == "active"]:
        q_str = "; ".join(f"{q.title}({q.progress or '进行中'})" for q in active_q[:6])
        lines.append(f"- 活跃任务: {q_str}")
    if data.events:
        lines.append(f"- 近期世界事件: {'; '.join(e.title for e in data.events[-5:])}")
    if include_delta_protocol:
        lines.append(
            f"若本轮剧情引发状态变化, 请在正文末尾附加合法 JSON 增量块 "
            f"{DELTA_OPEN_TAG}{{...}}{DELTA_CLOSE_TAG}, 仅含变动字段且严禁包含 HTML/CSS 样式类。"
        )
    return "\n".join(lines)


__all__ = [
    "DEFAULT_CONTROL_VARIABLES",
    "DELTA_CLOSE_TAG",
    "DELTA_OPEN_TAG",
    "InventoryItem",
    "NarrativeDeltaFilter",
    "NarrativeStateData",
    "ProtagonistState",
    "QuestItem",
    "RelationshipItem",
    "TimeLocationState",
    "WorldEventItem",
    "build_default_narrative_state_payloads",
    "merge_control_variables",
    "merge_narrative_delta",
    "sanitize_semantic_text",
    "serialize_narrative_state_prompt",
    "to_narrative_state_data",
]
