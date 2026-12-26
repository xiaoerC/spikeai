"""SillyTavern V2 / V3 PNG 与 JSON 角色卡无损编解码及安全序言渲染服务。

所有 Pillow 图像编解码均通过 ``asyncio.to_thread`` 卸载至工作线程执行, 避免阻塞事件循环;
解码前强制校验 PNG 魔数、文本元数据块上限 (5 MB) 与像素总数上限 (25_000_000 防解压炸弹)。

Usage:
    from app.services.card_codec_service import (
        build_character_card_json,
        export_character_card_png,
        parse_character_card_json,
        parse_character_card_png,
    )
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import html
import io
import json
import struct
import zlib
from typing import Any, Final, Literal

from PIL import Image, PngImagePlugin, UnidentifiedImageError

from app.core.errors import BadRequestException
from app.models.character import Character
from app.models.world_book import WorldBook
from app.schemas.character import (
    ParsedCharacterCard,
    ParsedWorldBook,
    ParsedWorldBookEntry,
    ProloguePreviewData,
    ProloguePreviewRequest,
    WorldBookPosition,
    WorldBookSelectiveLogic,
)

MAX_IMAGE_PIXELS: Final[int] = 25_000_000
MAX_TEXT_CHUNK_BYTES: Final[int] = 5 * 1024 * 1024
FALLBACK_CARD_WIDTH: Final[int] = 512
FALLBACK_CARD_HEIGHT: Final[int] = 682
FALLBACK_CARD_BG_RGB: Final[tuple[int, int, int]] = (20, 20, 24)

_PNG_MAGIC: Final[bytes] = b"\x89PNG\r\n\x1a\n"
_TEXT_CHUNK_TYPES: Final[frozenset[bytes]] = frozenset({b"tEXt", b"iTXt", b"zTXt"})
_CARD_CHUNK_KEYS: Final[frozenset[str]] = frozenset({"chara", "ccv3"})

_SELECTIVE_LOGIC_MAP: Final[dict[object, WorldBookSelectiveLogic]] = {
    0: "and_any", 1: "not_all", 2: "not_any", 3: "and_all",
    "0": "and_any", "1": "not_all", "2": "not_any", "3": "and_all",
    "and_any": "and_any", "and_all": "and_all", "not_any": "not_any", "not_all": "not_all",
}
_POSITION_MAP: Final[dict[object, WorldBookPosition]] = {
    0: "before_char", 1: "after_char", 2: "before_an", 3: "after_an", 4: "at_depth",
    "0": "before_char", "1": "after_char", "2": "before_an", "3": "after_an", "4": "at_depth",
    "before_char": "before_char", "after_char": "after_char",
    "before_an": "before_an", "after_an": "after_an", "at_depth": "at_depth",
}

Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


def _clamp_int(raw: object, default: int, minimum: int, maximum: int) -> int:
    """安全解析整数并钳制在指定闭区间内。"""
    if isinstance(raw, bool):
        return default
    if isinstance(raw, int):
        val = raw
    elif isinstance(raw, float):
        val = int(raw)
    elif isinstance(raw, str):
        try:
            val = int(raw.strip())
        except ValueError:
            return default
    else:
        return default
    return max(minimum, min(maximum, val))


def _as_str(raw: object, *, max_len: int | None = None) -> str:
    """安全转换为字符串并按需截断最大长度。"""
    text = raw if isinstance(raw, str) else ""
    return text[:max_len] if max_len is not None else text


def _as_dict(raw: object) -> dict[str, Any]:
    """安全提取字典对象, 非字典返回空字典。"""
    return raw if isinstance(raw, dict) else {}


def _as_str_list(raw: object, *, split_commas: bool = False) -> list[str]:
    """将列表或逗号分隔字符串规范化为去空白非空字符串数组。"""
    items: list[str] = []
    if isinstance(raw, str):
        parts = raw.split(",") if split_commas else [raw]
        items = [part.strip() for part in parts if part.strip()]
    elif isinstance(raw, list):
        items = [elem.strip() for elem in raw if isinstance(elem, str) and elem.strip()]
    return list(dict.fromkeys(items))


def _validate_png_chunks_sync(image_bytes: bytes) -> None:
    """扫描 PNG 魔数与 Chunk 帧结构, 提前拦截损坏帧与超过 5 MB 的文本块。"""
    if len(image_bytes) < len(_PNG_MAGIC) + 12 or not image_bytes.startswith(_PNG_MAGIC):
        raise BadRequestException("文件不是合法的 PNG 图像")

    offset, total_len, seen_iend = len(_PNG_MAGIC), len(image_bytes), False
    while offset < total_len:
        if offset + 12 > total_len:
            raise BadRequestException("PNG 数据块结构损坏或已截断")
        chunk_len = struct.unpack(">I", image_bytes[offset : offset + 4])[0]
        chunk_type = image_bytes[offset + 4 : offset + 8]
        if chunk_type in _TEXT_CHUNK_TYPES and chunk_len > MAX_TEXT_CHUNK_BYTES:
            raise BadRequestException("PNG 文本元数据块超过大小上限 (5 MB)")
        chunk_end = offset + 12 + chunk_len
        if chunk_end > total_len:
            raise BadRequestException("PNG 数据块长度越界或文件不完整")
        offset = chunk_end
        if chunk_type == b"IEND":
            seen_iend = True
            break

    if not seen_iend:
        raise BadRequestException("PNG 文件缺少结束块 (IEND)")


def _loads_json_dict(raw_bytes: bytes) -> dict[str, Any]:
    """解析 UTF-8 JSON 字节流并校验顶层为 JSON 对象。"""
    if not raw_bytes:
        raise BadRequestException("角色卡 JSON 内容为空")
    if len(raw_bytes) > MAX_TEXT_CHUNK_BYTES:
        raise BadRequestException("角色卡 JSON 超过大小上限 (5 MB)")
    try:
        parsed: object = json.loads(raw_bytes.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BadRequestException("角色卡 JSON 格式非法或编码错误") from exc
    if not isinstance(parsed, dict):
        raise BadRequestException("角色卡 JSON 顶层结构必须为对象")
    return parsed


def _decode_card_b64_json(raw_b64: str) -> dict[str, Any]:
    """校验长度上限并将 Base64 编码的 UTF-8 JSON 元数据解码为字典。"""
    if len(raw_b64.encode("utf-8", errors="strict")) > MAX_TEXT_CHUNK_BYTES:
        raise BadRequestException("角色卡文本元数据超过大小上限 (5 MB)")
    compact = "".join(raw_b64.split())
    if not compact:
        raise BadRequestException("角色卡元数据块内容为空")
    if (rem := len(compact) % 4) in (2, 3):
        compact += "=" * (4 - rem)
    try:
        json_bytes = base64.b64decode(compact.encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
        raise BadRequestException("角色卡 Base64 元数据损坏") from exc
    return _loads_json_dict(json_bytes)


def _parse_world_book(raw_book: object, *, fallback_name: str) -> ParsedWorldBook | None:
    """将 SillyTavern 内嵌 character_book 规整为单轨 ParsedWorldBook 结构。"""
    if not isinstance(raw_book, dict):
        return None
    raw_entries = raw_book.get("entries")
    if isinstance(raw_entries, list):
        entry_dicts = [item for item in raw_entries if isinstance(item, dict)]
    elif isinstance(raw_entries, dict):
        entry_dicts = [item for item in raw_entries.values() if isinstance(item, dict)]
    else:
        entry_dicts = []

    entries: list[ParsedWorldBookEntry] = []
    for idx, entry in enumerate(entry_dicts):
        content = _as_str(entry.get("content"))
        keys = _as_str_list(entry.get("keys") or entry.get("key"), split_commas=True)
        sec_keys = _as_str_list(
            entry.get("secondary_keys") or entry.get("keysecondary"), split_commas=True
        )
        if not content.strip() and not keys:
            continue
        ext = _as_dict(entry.get("extensions"))
        raw_logic = entry.get("selective_logic", ext.get("selectiveLogic", "and_any"))
        raw_pos = entry.get("position", ext.get("position", "before_char"))
        raw_depth = entry.get("depth", ext.get("depth", 4))
        enabled = (
            bool(entry["enabled"])
            if "enabled" in entry
            else (not bool(entry["disable"]) if "disable" in entry else True)
        )
        title = _as_str(entry.get("name") or entry.get("comment"), max_len=160).strip()
        entries.append(
            ParsedWorldBookEntry(
                title=title or f"词条 {idx + 1}", keys=keys, secondary_keys=sec_keys,
                selective=bool(entry.get("selective", False)),
                selective_logic=_SELECTIVE_LOGIC_MAP.get(raw_logic, "and_any"),
                content=content, constant=bool(entry.get("constant", False)), enabled=enabled,
                insertion_order=_clamp_int(
                    entry.get("insertion_order", entry.get("order", 100)), 100, 0, 100_000
                ),
                position=_POSITION_MAP.get(raw_pos, "before_char"),
                depth=_clamp_int(raw_depth, 4, 0, 50),
            )
        )

    book_name = _as_str(raw_book.get("name"), max_len=120).strip()
    if not entries and not book_name:
        return None
    book_ext = _as_dict(raw_book.get("extensions"))
    return ParsedWorldBook(
        name=book_name or f"{fallback_name} 的世界书"[:120],
        description=_as_str(raw_book.get("description")),
        scan_depth=_clamp_int(raw_book.get("scan_depth"), 6, 1, 50),
        token_budget=_clamp_int(raw_book.get("token_budget"), 2048, 128, 32768),
        recursive_scan=bool(
            raw_book.get("recursive_scanning", raw_book.get("recursive_scan", False))
        ),
        max_recursion_depth=_clamp_int(
            raw_book.get("max_recursion_depth", book_ext.get("max_recursion_depth", 2)), 2, 0, 3
        ),
        entries=entries,
    )


def _normalize_card_dict(payload: dict[str, Any], *, source_sha256: str) -> ParsedCharacterCard:
    """将 V2/V3 原始角色卡字典规范化为 ParsedCharacterCard。"""
    spec, data_obj = payload.get("spec"), payload.get("data")
    if spec == "chara_card_v3" and isinstance(data_obj, dict):
        spec_version: Literal["v2", "v3"] = "v3"
        src: dict[str, Any] = data_obj
    elif spec == "chara_card_v2" and isinstance(data_obj, dict):
        spec_version, src = "v2", {**payload, **data_obj}
    else:
        spec_version, src = "v2", payload

    name = _as_str(src.get("name"), max_len=120).strip()
    if not name:
        raise BadRequestException("角色卡缺少有效的角色名称 (name)")

    extensions: dict[str, Any] = dict(_as_dict(src.get("extensions")))
    if spec_version == "v3" and isinstance(src.get("assets"), list) and src["assets"]:
        extensions.setdefault("st_v3_assets", src["assets"])
    spikeai_ext = _as_dict(extensions.get("spikeai"))

    return ParsedCharacterCard(
        spec_version=spec_version, name=name,
        tagline=_as_str(spikeai_ext.get("tagline"), max_len=280).strip(),
        description=_as_str(src.get("description")),
        personality=_as_str(src.get("personality")),
        scenario=_as_str(src.get("scenario")),
        first_message=_as_str(src.get("first_mes") or src.get("first_message")),
        alternate_greetings=_as_str_list(src.get("alternate_greetings")),
        example_dialogues=_as_str(src.get("mes_example") or src.get("example_dialogues")),
        system_prompt=_as_str(src.get("system_prompt")),
        post_history_instructions=_as_str(src.get("post_history_instructions")),
        creator_notes=_as_str(src.get("creator_notes") or src.get("creatorcomment")),
        creator=_as_str(src.get("creator"), max_len=120).strip(),
        character_version=_as_str(src.get("character_version"), max_len=32).strip() or "1.0.0",
        tags=_as_str_list(src.get("tags"), split_commas=True)[:20],
        extensions=extensions,
        world_book=_parse_world_book(src.get("character_book"), fallback_name=name),
        source_sha256=source_sha256,
    )


def _extract_png_card_sync(image_bytes: bytes) -> ParsedCharacterCard:
    """在工作线程中校验 PNG 安全边界并提取 ccv3/chara 角色卡元数据。"""
    _validate_png_chunks_sync(image_bytes)
    sha256_hex = hashlib.sha256(image_bytes).hexdigest()
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            if img.format != "PNG":
                raise BadRequestException("文件不是合法的 PNG 图像")
            if img.width <= 0 or img.height <= 0 or img.width * img.height > MAX_IMAGE_PIXELS:
                raise BadRequestException("PNG 图片像素超出安全上限")
            text_map: dict[str, str] = {}
            raw_text = getattr(img, "text", None)
            if isinstance(raw_text, dict):
                for key, val in raw_text.items():
                    if isinstance(key, str) and isinstance(val, str):
                        text_map[key] = val
            for info_key, info_val in img.info.items():
                if isinstance(info_key, str) and isinstance(info_val, str):
                    text_map.setdefault(info_key, info_val)
            img.load()
    except BadRequestException:
        raise
    except Image.DecompressionBombError as exc:
        raise BadRequestException("PNG 图片像素超出安全上限, 拒绝解压") from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, zlib.error) as exc:
        raise BadRequestException("PNG 图像文件已损坏或无法解析") from exc

    raw_b64 = text_map.get("ccv3") or text_map.get("chara")
    if not raw_b64 or not raw_b64.strip():
        raise BadRequestException("PNG 角色卡缺少 ccv3 或 chara 元数据块")
    return _normalize_card_dict(_decode_card_b64_json(raw_b64), source_sha256=sha256_hex)


async def parse_character_card_png(image_bytes: bytes) -> ParsedCharacterCard:
    """异步解析 SillyTavern V2/V3 PNG 角色卡 (优先读取 ccv3, 退化读取 chara)。"""
    return await asyncio.to_thread(_extract_png_card_sync, image_bytes)


def parse_character_card_json(raw_bytes: bytes) -> ParsedCharacterCard:
    """解析裸 SillyTavern V2/V3 JSON 角色卡字节流。"""
    payload = _loads_json_dict(raw_bytes)
    return _normalize_card_dict(payload, source_sha256=hashlib.sha256(raw_bytes).hexdigest())


def _build_world_book_payload(world_book: WorldBook | None) -> dict[str, Any] | None:
    """将单轨 WorldBook ORM 实体序列化为 SillyTavern character_book 字典。"""
    if world_book is None:
        return None
    ordered = sorted(world_book.entries, key=lambda item: item.insertion_order)
    return {
        "name": world_book.name,
        "description": world_book.description,
        "scan_depth": world_book.scan_depth,
        "token_budget": world_book.token_budget,
        "recursive_scanning": world_book.recursive_scan,
        "extensions": {"max_recursion_depth": world_book.max_recursion_depth},
        "entries": [
            {
                "id": idx, "name": entry.title, "comment": entry.title,
                "keys": list(entry.keys or []), "secondary_keys": list(entry.secondary_keys or []),
                "selective": entry.selective, "selective_logic": entry.selective_logic,
                "content": entry.content, "constant": entry.constant, "enabled": entry.enabled,
                "insertion_order": entry.insertion_order, "position": entry.position,
                "extensions": {"depth": entry.depth, "position": entry.position},
            }
            for idx, entry in enumerate(ordered)
        ],
    }


def build_character_card_json(
    character: Character,
    world_book: WorldBook | None = None,
    *,
    spec_version: Literal["v2", "v3"] = "v3",
    creator_name: str = "",
) -> dict[str, Any]:
    """将角色实体与关联单轨世界书装配为标准 SillyTavern V2 或 V3 角色卡 JSON。"""
    extensions = dict(character.extensions or {})
    if character.tagline:
        spikeai_meta = dict(_as_dict(extensions.get("spikeai")))
        spikeai_meta["tagline"] = character.tagline
        extensions["spikeai"] = spikeai_meta

    core_data: dict[str, Any] = {
        "name": character.name, "description": character.description,
        "personality": character.personality, "scenario": character.scenario,
        "first_mes": character.first_message, "mes_example": character.example_dialogues,
        "creator_notes": character.creator_notes, "system_prompt": character.system_prompt,
        "post_history_instructions": character.post_history_instructions,
        "alternate_greetings": list(character.alternate_greetings or []),
        "tags": list(character.tags or []), "creator": creator_name,
        "character_version": character.character_version,
        "extensions": extensions, "character_book": _build_world_book_payload(world_book),
    }
    if spec_version == "v2":
        return core_data
    assets = extensions.get("st_v3_assets")
    return {
        "spec": "chara_card_v3", "spec_version": "3.0",
        "data": {**core_data, "assets": list(assets) if isinstance(assets, list) else []},
    }


def _encode_png_card_sync(
    image_bytes: bytes, v2_payload: dict[str, Any], v3_payload: dict[str, Any] | None
) -> bytes:
    """在工作线程中保留非 chara/ccv3 文本块并无损写入标准角色卡元数据块。"""
    if not image_bytes:
        raise BadRequestException("底图字节流不能为空")
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            if img.width <= 0 or img.height <= 0 or img.width * img.height > MAX_IMAGE_PIXELS:
                raise BadRequestException("导出底图像素超出安全上限")
            pnginfo = PngImagePlugin.PngInfo()
            raw_text = getattr(img, "text", None)
            if isinstance(raw_text, dict):
                for key, val in raw_text.items():
                    if not (isinstance(key, str) and isinstance(val, str)):
                        continue
                    if key.lower() not in _CARD_CHUNK_KEYS:
                        (pnginfo.add_text if val.isascii() else pnginfo.add_itxt)(key, val)
            v2_b64 = base64.b64encode(
                json.dumps(v2_payload, ensure_ascii=False).encode("utf-8")
            ).decode("ascii")
            pnginfo.add_text("chara", v2_b64)
            if v3_payload is not None:
                v3_b64 = base64.b64encode(
                    json.dumps(v3_payload, ensure_ascii=False).encode("utf-8")
                ).decode("ascii")
                pnginfo.add_text("ccv3", v3_b64)
            output = io.BytesIO()
            img.save(output, format="PNG", pnginfo=pnginfo)
            return output.getvalue()
    except BadRequestException:
        raise
    except Image.DecompressionBombError as exc:
        raise BadRequestException("导出底图像素超出安全上限") from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise BadRequestException("导出底图损坏或格式不受支持") from exc


async def export_character_card_png(
    image_bytes: bytes,
    character: Character,
    world_book: WorldBook | None = None,
    *,
    spec_version: Literal["v2", "v3"] = "v3",
    creator_name: str = "",
) -> bytes:
    """异步导出含 SillyTavern 元数据与单轨世界书的无损 PNG 角色卡。"""
    v2_payload = build_character_card_json(
        character, world_book, spec_version="v2", creator_name=creator_name
    )
    v3_payload = (
        build_character_card_json(
            character, world_book, spec_version="v3", creator_name=creator_name
        )
        if spec_version == "v3"
        else None
    )
    return await asyncio.to_thread(_encode_png_card_sync, image_bytes, v2_payload, v3_payload)


def _generate_fallback_png_sync(width: int, height: int) -> bytes:
    """生成纯暗夜底色 512x682 PNG 兜底封面。"""
    output = io.BytesIO()
    Image.new("RGB", (width, height), FALLBACK_CARD_BG_RGB).save(output, format="PNG")
    return output.getvalue()


async def generate_fallback_card_png(
    width: int = FALLBACK_CARD_WIDTH, height: int = FALLBACK_CARD_HEIGHT
) -> bytes:
    """异步生成 512x682 暗夜底色兜底 PNG 字节流, 供无封面角色导出使用。"""
    return await asyncio.to_thread(_generate_fallback_png_sync, width, height)


def render_prologue_preview(request: ProloguePreviewRequest) -> ProloguePreviewData:
    """从结构化角色人设生成经严格 HTML 转义的安全序言展示片段 (零外部 LLM 依赖)。"""
    esc = html.escape
    parts: list[str] = [
        f'<section class="naro-prologue naro-prologue--{esc(request.theme)}">',
        '<header class="naro-prologue__header">',
        f'<h2 class="naro-prologue__title">{esc(request.name)}</h2>',
    ]
    if request.tagline:
        parts.append(f'<p class="naro-prologue__tagline">{esc(request.tagline)}</p>')
    if request.tags:
        badges = "".join(
            f'<span class="naro-prologue__tag">{esc(tag)}</span>' for tag in request.tags
        )
        parts.append(f'<div class="naro-prologue__tags">{badges}</div>')
    parts.append("</header>")

    for heading, body in (
        ("人物剪影", request.description),
        ("性格侧写", request.personality),
        ("幕启场景", request.scenario),
    ):
        if cleaned := body.strip():
            paragraphs = "".join(
                f"<p>{esc(line.strip())}</p>" for line in cleaned.splitlines() if line.strip()
            )
            parts.append(
                f'<div class="naro-prologue__section"><h3>{heading}</h3>{paragraphs}</div>'
            )
    if request.first_message.strip():
        quote_lines = "<br />".join(
            esc(line.strip()) for line in request.first_message.splitlines() if line.strip()
        )
        parts.append(f'<blockquote class="naro-prologue__opening">{quote_lines}</blockquote>')
    parts.append("</section>")

    summary_parts = [
        p.strip() for p in (request.tagline, request.description, request.scenario) if p.strip()
    ]
    return ProloguePreviewData(
        prologue_html="\n".join(parts),
        theme=request.theme,
        plain_summary=" | ".join(summary_parts)[:240] or request.name,
    )


__all__ = [
    "FALLBACK_CARD_HEIGHT", "FALLBACK_CARD_WIDTH", "MAX_IMAGE_PIXELS", "MAX_TEXT_CHUNK_BYTES",
    "ParsedCharacterCard", "ParsedWorldBook", "ParsedWorldBookEntry",
    "build_character_card_json", "export_character_card_png", "generate_fallback_card_png",
    "parse_character_card_json", "parse_character_card_png", "render_prologue_preview",
]
