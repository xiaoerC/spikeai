"""角色卡市场、SillyTavern V2/V3 无损编解码、互动打赏与上传代理单元测试套件。

使用进程内轻量异步数据库桩与临时本地存储目录 (零 PG/Redis/MinIO 依赖), 覆盖:
- SillyTavern V2/V3 PNG 与 JSON 无损编解码往返 (含中文、备用开场白、内嵌世界书与非 chara 元数据)
- 超大/损坏/无 chara 块 PNG 安全拦截 (MAX_IMAGE_PIXELS 与 5 MB 文本块上限)
- 导入含 character_book 的 PNG 时单轨写入 WorldBook + WorldBookEntry
- IDOR 防护 (非本人无法查看/导出/查评论 draft/private/banned 角色, 抛出 NotFoundException)
- banned 角色禁止创作者自助切换为 published
- 互动计数 (点赞/收藏切换、评分新增与修改精确维护 rating_count/rating_sum、禁止自关注、评论软删)
- 打赏强校验 Idempotency-Key、防自赏、重放不重复累计数与 WalletService.transfer_tip 透传
- 上传代理图片魔数拦截 (拒绝 SVG/脚本、接受 PNG/JPEG/WEBP)、超体积拦截与路径遍历阻断
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import struct
import uuid
import zlib
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport
from PIL import Image, PngImagePlugin
from sqlalchemy.dialects import postgresql
from sqlalchemy.sql.elements import False_, Null, True_

from app.api.v1.character import router as character_router
from app.api.v1.upload import router as upload_router
from app.config import Settings
from app.core.database import get_async_db
from app.core.errors import BadRequestException, ForbiddenException, NotFoundException
from app.core.rate_limit import clear_memory_buckets
from app.core.security import get_current_user, get_optional_user
from app.core.storage import ObjectStorageClient
from app.main import RequestIDMiddleware, _register_exception_handlers
from app.models.character import (
    Character,
    CharacterComment,
    CharacterFollow,
    CharacterInteraction,
    CharacterMetrics,
)
from app.models.user import User, UserProfile, WalletTransaction
from app.models.world_book import WorldBook, WorldBookEntry
from app.schemas.character import (
    CharacterCommentCreateRequest,
    CharacterCreateRequest,
    CharacterStatusUpdateRequest,
    CharacterTipRequest,
    CharacterUpdateRequest,
    ProloguePreviewRequest,
)
from app.schemas.wallet import TransferTipData
from app.services.card_codec_service import (
    FALLBACK_CARD_HEIGHT,
    FALLBACK_CARD_WIDTH,
    MAX_TEXT_CHUNK_BYTES,
    build_character_card_json,
    export_character_card_png,
    generate_fallback_card_png,
    parse_character_card_json,
    parse_character_card_png,
)
from app.services.character_interaction_service import CharacterInteractionService
from app.services.character_service import CharacterService
from app.services.wallet_service import WalletService

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


@pytest.fixture(autouse=True)
def _isolate_rate_limit_redis(monkeypatch: pytest.MonkeyPatch) -> None:
    """单元测试中强制限流器退回内存桶并清空历史计数, 避免外部 Redis 探测超时。"""
    clear_memory_buckets()

    def _offline_redis() -> Any:
        raise OSError("unit-test-offline-redis")

    monkeypatch.setattr("app.core.rate_limit.get_redis_client", _offline_redis)


def _pack_png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    """按 PNG 规范封装单帧 Chunk (长度 + 类型 + 数据 + CRC32)。"""
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _make_base_png(
    size: tuple[int, int] = (32, 32),
    *,
    text_chunks: dict[str, str] | None = None,
    itxt_chunks: dict[str, str] | None = None,
) -> bytes:
    """生成带可选 ASCII tEXt 与 UTF-8 iTXt 非角色卡元数据的合法测试 PNG。"""
    buf = io.BytesIO()
    pnginfo = PngImagePlugin.PngInfo()
    for key, val in (text_chunks or {}).items():
        pnginfo.add_text(key, val)
    for key, val in (itxt_chunks or {}).items():
        pnginfo.add_itxt(key, val)
    Image.new("RGBA", size, (30, 24, 48, 255)).save(buf, format="PNG", pnginfo=pnginfo)
    return buf.getvalue()


def _make_jpeg_bytes() -> bytes:
    """生成合法最小 JPEG 图像字节流。"""
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), (120, 80, 40)).save(buf, format="JPEG")
    return buf.getvalue()


def _make_webp_bytes() -> bytes:
    """生成合法最小 WEBP 图像字节流。"""
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), (40, 120, 80)).save(buf, format="WEBP")
    return buf.getvalue()


def _make_bomb_png_header(width: int, height: int) -> bytes:
    """构造声明超大像素分辨率的轻量 PNG 头部载荷以触发 MAX_IMAGE_PIXELS 拦截。"""
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat_data = zlib.compress(b"\x00\x00\x00\x00")
    return (
        _PNG_MAGIC
        + _pack_png_chunk(b"IHDR", ihdr_data)
        + _pack_png_chunk(b"IDAT", idat_data)
        + _pack_png_chunk(b"IEND", b"")
    )


def _make_user(username: str = "创作者甲") -> tuple[User, UserProfile]:
    """构造内存 User 与 UserProfile 实体对。"""
    now = datetime.now(UTC)
    uid = uuid.uuid4()
    user = User(
        id=uid,
        email=f"{uid.hex[:8]}@example.com",
        hashed_password="hashed",
        status="active",
        token_version=1,
        invite_code=uid.hex[:8].upper(),
        created_at=now,
        updated_at=now,
    )
    profile = UserProfile(
        user_id=uid,
        username=username,
        avatar_url="/api/v1/upload/files/avatars/creator.png",
        bio="叙梦创作者",
        player_xp=0,
        player_level=1,
        creator_xp=0,
        creator_level=3,
        created_at=now,
        updated_at=now,
    )
    return user, profile


def _make_character(
    creator_id: uuid.UUID,
    *,
    name: str = "雾都占星师·沈星澜",
    status: str = "published",
    avatar_url: str = "",
) -> tuple[Character, CharacterMetrics]:
    """构造含中文与扩展字段的内存 Character 及 CharacterMetrics 实体对。"""
    now = datetime.now(UTC)
    cid = uuid.uuid4()
    char = Character(
        id=cid,
        creator_id=creator_id,
        name=name,
        tagline="钟楼顶层掌管星图与旧约的守秘人",
        category="fantasy",
        avatar_url=avatar_url,
        banner_url="",
        description="身披黑曜织金斗篷的雾都占星师, 精通古星象推演与秘银炼金。",
        personality="冷静克制、言辞优雅, 偶露锋芒。",
        scenario="永夜细雨中的黑曜钟楼观测室。",
        first_message="「你比星盘预言的时辰早到了三分钟。」",
        alternate_greetings=["「雨夜来客, 请先收起你的短刃。」", "「星轨已偏移, 坐吧。」"],
        example_dialogues="<START>\n{{user}}: 今夜星象如何?\n{{char}}: 暗金潮汐正在逼近。",
        system_prompt="保持古典暗夜叙事腔调。",
        post_history_instructions="回复控制在两段以内。",
        creator_notes="推荐搭配暗夜世界书使用。",
        prologue_html="",
        tags=["奇幻", "占星", "悬疑"],
        extensions={
            "custom_flag": True,
            "st_v3_assets": [{"type": "icon", "uri": "ccdefault:", "name": "main", "ext": "png"}],
        },
        character_version="2.1.0",
        spec_version="v3",
        is_nsfw=False,
        status=status,
        review_note="",
        published_at=now if status == "published" else None,
        source_card_sha256="",
        created_at=now,
        updated_at=now,
    )
    metrics = CharacterMetrics(
        character_id=cid,
        view_count=0,
        chat_count=0,
        message_count=0,
        like_count=0,
        favorite_count=0,
        comment_count=0,
        rating_count=0,
        rating_sum=0,
        tip_total_coins=0,
        hot_score=0.0,
        created_at=now,
        updated_at=now,
    )
    char.metrics = metrics
    return char, metrics


def _make_world_book(owner_id: uuid.UUID, character_id: uuid.UUID) -> WorldBook:
    """构造带两条中文字段词条的单轨 WorldBook 实体。"""
    now = datetime.now(UTC)
    wb_id = uuid.uuid4()
    wb = WorldBook(
        id=wb_id,
        owner_user_id=owner_id,
        character_id=character_id,
        name="雾都星象法典",
        description="黑曜钟楼与星轨禁术设定集",
        is_public=True,
        scan_depth=8,
        token_budget=3072,
        recursive_scan=True,
        max_recursion_depth=2,
        version=1,
        created_at=now,
        updated_at=now,
    )
    e1 = WorldBookEntry(
        id=uuid.uuid4(),
        world_book_id=wb_id,
        title="黑曜钟楼",
        keys=["钟楼", "观测室"],
        secondary_keys=["星盘"],
        selective=True,
        selective_logic="and_any",
        content="黑曜钟楼矗立于旧城区中央, 顶层悬浮着青铜星盘。",
        content_digest=hashlib.sha256("黑曜钟楼".encode()).hexdigest(),
        constant=False,
        enabled=True,
        insertion_order=10,
        position="before_char",
        depth=4,
        token_count=24,
        embedding=None,
        created_at=now,
        updated_at=now,
    )
    e2 = WorldBookEntry(
        id=uuid.uuid4(),
        world_book_id=wb_id,
        title="暗金星约",
        keys=["星约", "禁术"],
        secondary_keys=[],
        selective=False,
        selective_logic="and_all",
        content="违背星约者将在子夜失去全部记忆。",
        content_digest=hashlib.sha256("暗金星约".encode()).hexdigest(),
        constant=True,
        enabled=True,
        insertion_order=20,
        position="at_depth",
        depth=2,
        token_count=18,
        embedding=None,
        created_at=now,
        updated_at=now,
    )
    wb.entries = [e1, e2]
    return wb


class _FakeScalarResult:
    """模拟 SQLAlchemy ScalarResult 集合接口。"""

    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)


class _FakeExecuteResult:
    """模拟 SQLAlchemy Result 标量与集合读取接口。"""

    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalar_one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None

    def scalar_one(self) -> Any:
        assert self._rows, "期望查询至少返回一条标量结果"
        return self._rows[0]

    def scalars(self) -> _FakeScalarResult:
        return _FakeScalarResult(self._rows)


def _extract_conditions(stmt: Any) -> list[tuple[str, str, Any]]:
    """提取 SQLAlchemy Select WHERE 子句中的 (列名, 操作符, 目标值) 列表。"""
    conditions: list[tuple[str, str, Any]] = []

    def _walk(expr: Any) -> None:
        if expr is None:
            return
        clauses = getattr(expr, "clauses", None)
        if clauses is not None:
            for child in clauses:
                _walk(child)
            return
        left = getattr(expr, "left", None)
        right = getattr(expr, "right", None)
        operator = getattr(expr, "operator", None)
        if left is None or operator is None:
            return
        col_name = getattr(left, "name", str(left))
        op_name = getattr(operator, "__name__", str(operator))
        if isinstance(right, Null):
            val: Any = None
        elif isinstance(right, True_):
            val = True
        elif isinstance(right, False_):
            val = False
        else:
            val = getattr(right, "value", right)
        conditions.append((col_name, op_name, val))

    for criterion in getattr(stmt, "_where_criteria", ()):
        _walk(criterion)
    return conditions


def _matches_conditions(obj: Any, conditions: list[tuple[str, str, Any]]) -> bool:
    """判断内存 ORM 对象是否满足解析出的 WHERE 条件列表。"""
    for col, op_name, val in conditions:
        actual = getattr(obj, col, None)
        if op_name in ("eq", "is_"):
            if actual != val:
                return False
        elif op_name in ("ne", "is_not"):
            if actual == val:
                return False
        elif op_name == "in_op" and actual not in val:
            return False
    return True


class FakeCharacterDB:
    """进程内轻量异步数据库会话桩, 支撑角色/世界书/互动/评论/关注与流水查询。"""

    def __init__(self) -> None:
        self.users: list[User] = []
        self.profiles: list[UserProfile] = []
        self.characters: list[Character] = []
        self.metrics: list[CharacterMetrics] = []
        self.interactions: list[CharacterInteraction] = []
        self.comments: list[CharacterComment] = []
        self.follows: list[CharacterFollow] = []
        self.world_books: list[WorldBook] = []
        self.world_book_entries: list[WorldBookEntry] = []
        self.wallet_transactions: list[WalletTransaction] = []
        self.executed_sql: list[str] = []
        self.commit_count: int = 0
        self.flush_count: int = 0

    def _store_for(self, entity: type[Any]) -> list[Any]:
        mapping: dict[type[Any], list[Any]] = {
            User: self.users,
            UserProfile: self.profiles,
            Character: self.characters,
            CharacterMetrics: self.metrics,
            CharacterInteraction: self.interactions,
            CharacterComment: self.comments,
            CharacterFollow: self.follows,
            WorldBook: self.world_books,
            WorldBookEntry: self.world_book_entries,
            WalletTransaction: self.wallet_transactions,
        }
        return mapping[entity]

    def add(self, instance: Any) -> None:
        store = self._store_for(type(instance))
        if instance not in store:
            store.append(instance)

    def add_all(self, instances: list[Any]) -> None:
        for item in instances:
            self.add(item)

    async def delete(self, instance: Any) -> None:
        store = self._store_for(type(instance))
        if instance in store:
            store.remove(instance)

    async def flush(self) -> None:
        self.flush_count += 1

    async def commit(self) -> None:
        self.commit_count += 1

    async def rollback(self) -> None:
        return None

    async def execute(self, stmt: Any) -> _FakeExecuteResult:
        compiled = stmt.compile(dialect=postgresql.dialect())
        sql_text = str(compiled)
        self.executed_sql.append(sql_text)
        conditions = _extract_conditions(stmt)

        if "count(" in sql_text.lower():
            entity = self._infer_entity(sql_text)
            matched = [r for r in self._store_for(entity) if _matches_conditions(r, conditions)]
            return _FakeExecuteResult([len(matched)])

        col_descs = getattr(stmt, "column_descriptions", [])
        entity = col_descs[0]["entity"] if col_descs and col_descs[0].get("entity") else None
        if entity is None:
            entity = self._infer_entity(sql_text)

        rows = [r for r in self._store_for(entity) if _matches_conditions(r, conditions)]

        if entity is WorldBook:
            for wb in rows:
                wb.entries = [e for e in self.world_book_entries if e.world_book_id == wb.id]
            rows.sort(key=lambda r: r.created_at, reverse=True)
        elif entity is Character:
            metrics_by_cid = {m.character_id: m for m in self.metrics}
            for char in rows:
                char.metrics = metrics_by_cid.get(char.id, char.metrics)
        elif entity is CharacterComment:
            rows.sort(key=lambda r: (r.created_at, r.id), reverse=True)

        offset_val = getattr(stmt, "_offset_clause", None)
        limit_val = getattr(stmt, "_limit_clause", None)
        start = int(getattr(offset_val, "value", 0) or 0)
        end = start + int(getattr(limit_val, "value", len(rows))) if limit_val is not None else None
        rows = rows[start:end]

        if col_descs and col_descs[0].get("expr") is not None:
            col_name = getattr(col_descs[0]["expr"], "name", None)
            if isinstance(col_name, str) and hasattr(entity, col_name):
                rows = [getattr(r, col_name) for r in rows]

        return _FakeExecuteResult(rows)

    @staticmethod
    def _infer_entity(sql_text: str) -> type[Any]:
        table_map: tuple[tuple[str, type[Any]], ...] = (
            ("FROM world_book_entries", WorldBookEntry),
            ("FROM world_books", WorldBook),
            ("FROM character_interactions", CharacterInteraction),
            ("FROM character_comments", CharacterComment),
            ("FROM character_follows", CharacterFollow),
            ("FROM character_metrics", CharacterMetrics),
            ("FROM characters", Character),
            ("FROM wallet_transactions", WalletTransaction),
            ("FROM user_profiles", UserProfile),
            ("FROM users", User),
        )
        for marker, model in table_map:
            if marker in sql_text:
                return model
        raise AssertionError(f"无法从测试 SQL 推断目标实体表: {sql_text}")


def _build_test_app(
    *, db: FakeCharacterDB, current_user: User | None
) -> FastAPI:
    """构造挂载 upload 与 character 路由的隔离 FastAPI 测试应用。"""
    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)
    _register_exception_handlers(app)
    app.include_router(upload_router, prefix="/api/v1")
    app.include_router(character_router, prefix="/api/v1")

    async def _override_db() -> AsyncIterator[FakeCharacterDB]:
        yield db

    async def _override_opt_user() -> User | None:
        return current_user

    app.dependency_overrides[get_async_db] = _override_db
    app.dependency_overrides[get_optional_user] = _override_opt_user
    if current_user is not None:
        async def _override_user() -> User:
            return current_user

        app.dependency_overrides[get_current_user] = _override_user
    return app


def _patch_local_storage(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, max_upload_mb: int = 1
) -> ObjectStorageClient:
    """将对象存储客户端与上传体积上限绑定至临时本地目录, 零外部 MinIO 依赖。"""
    settings = Settings.model_validate(
        {
            "APP_ENV": "test",
            "STORAGE_BACKEND": "local",
            "LOCAL_UPLOAD_DIR": str(tmp_path),
            "MAX_UPLOAD_SIZE_MB": max_upload_mb,
            "MINIO_ENDPOINT": "127.0.0.1:9000",
            "MINIO_BUCKET_NAME": "spikeai-test",
        }
    )
    client = ObjectStorageClient(local_base_dir=tmp_path)
    monkeypatch.setattr("app.core.storage.get_settings", lambda: settings)
    monkeypatch.setattr("app.api.v1.upload.get_settings", lambda: settings)
    monkeypatch.setattr("app.api.v1.upload.get_storage_client", lambda: client)
    monkeypatch.setattr("app.services.character_service.get_storage_client", lambda: client)
    return client


# ---------------------------------------------------------------------------
# 1. SillyTavern V2 / V3 PNG 与 JSON 无损编解码往返
# ---------------------------------------------------------------------------


async def test_v3_png_lossless_roundtrip_chinese_worldbook_and_non_chara_metadata() -> None:
    """V3 PNG 往返应无损保留中文、备用开场白、内嵌世界书及非 chara 文本/UTF-8 元数据。"""
    creator, _prof = _make_user("星辰编剧")
    char, _metrics = _make_character(creator.id)
    wb = _make_world_book(creator.id, char.id)
    base_png = _make_base_png(
        text_chunks={"Software": "SpikeAI Studio", "Copyright": "Naro 2026"},
        itxt_chunks={"Author": "叙梦画师", "Comment": "暗夜暖金立绘原稿"},
    )

    exported_png = await export_character_card_png(
        base_png, char, wb, spec_version="v3", creator_name="星辰编剧"
    )

    with Image.open(io.BytesIO(exported_png)) as img:
        assert img.format == "PNG"
        assert img.text["Software"] == "SpikeAI Studio"
        assert img.text["Copyright"] == "Naro 2026"
        assert img.text["Author"] == "叙梦画师"
        assert img.text["Comment"] == "暗夜暖金立绘原稿"
        assert "chara" in img.text
        assert "ccv3" in img.text

    parsed = await parse_character_card_png(exported_png)
    assert parsed.spec_version == "v3"
    assert parsed.name == char.name
    assert parsed.tagline == char.tagline
    assert parsed.description == char.description
    assert parsed.personality == char.personality
    assert parsed.scenario == char.scenario
    assert parsed.first_message == char.first_message
    assert parsed.alternate_greetings == char.alternate_greetings
    assert parsed.example_dialogues == char.example_dialogues
    assert parsed.system_prompt == char.system_prompt
    assert parsed.post_history_instructions == char.post_history_instructions
    assert parsed.creator_notes == char.creator_notes
    assert parsed.creator == "星辰编剧"
    assert parsed.character_version == "2.1.0"
    assert parsed.tags == ["奇幻", "占星", "悬疑"]
    assert parsed.extensions["custom_flag"] is True
    assert parsed.extensions["st_v3_assets"] == char.extensions["st_v3_assets"]
    assert parsed.source_sha256 == hashlib.sha256(exported_png).hexdigest()

    assert parsed.world_book is not None
    assert parsed.world_book.name == "雾都星象法典"
    assert parsed.world_book.scan_depth == 8
    assert parsed.world_book.token_budget == 3072
    assert parsed.world_book.recursive_scan is True
    assert parsed.world_book.max_recursion_depth == 2
    assert len(parsed.world_book.entries) == 2
    first_entry, second_entry = parsed.world_book.entries
    assert first_entry.title == "黑曜钟楼"
    assert first_entry.keys == ["钟楼", "观测室"]
    assert first_entry.secondary_keys == ["星盘"]
    assert first_entry.selective is True
    assert first_entry.selective_logic == "and_any"
    assert first_entry.position == "before_char"
    assert second_entry.title == "暗金星约"
    assert second_entry.constant is True
    assert second_entry.position == "at_depth"
    assert second_entry.depth == 2


async def test_v2_png_roundtrip_strips_stale_ccv3_and_preserves_metadata() -> None:
    """V2 PNG 导出应仅写入 chara 块、清除残留 ccv3 块并无损保留中文与非 chara 元数据。"""
    creator, _prof = _make_user("旧约作者")
    char, _metrics = _make_character(creator.id, name="银月剑客·陆寒")
    wb = _make_world_book(creator.id, char.id)
    base_png = _make_base_png(
        text_chunks={"Software": "PaletteV2", "ccv3": base64.b64encode(b"{}").decode("ascii")}
    )

    exported_png = await export_character_card_png(
        base_png, char, wb, spec_version="v2", creator_name="旧约作者"
    )

    with Image.open(io.BytesIO(exported_png)) as img:
        assert img.text["Software"] == "PaletteV2"
        assert "chara" in img.text
        assert "ccv3" not in img.text

    parsed = await parse_character_card_png(exported_png)
    assert parsed.spec_version == "v2"
    assert parsed.name == "银月剑客·陆寒"
    assert parsed.alternate_greetings == char.alternate_greetings
    assert parsed.world_book is not None
    assert len(parsed.world_book.entries) == 2


def test_v2_and_v3_json_lossless_roundtrip_and_wrapped_v2() -> None:
    """V2 扁平 JSON、V2 包装壳与 V3 JSON (含 UTF-8 BOM) 往返解析均应无损一致。"""
    creator, _prof = _make_user("脚本作者")
    char, _metrics = _make_character(creator.id)
    wb = _make_world_book(creator.id, char.id)

    v2_dict = build_character_card_json(char, wb, spec_version="v2", creator_name="脚本作者")
    assert "spec" not in v2_dict
    parsed_v2 = parse_character_card_json(json.dumps(v2_dict, ensure_ascii=False).encode("utf-8"))
    assert parsed_v2.spec_version == "v2"
    assert parsed_v2.name == char.name
    assert parsed_v2.alternate_greetings == char.alternate_greetings
    assert parsed_v2.world_book is not None
    assert len(parsed_v2.world_book.entries) == 2

    wrapped_v2 = {"spec": "chara_card_v2", "spec_version": "2.0", "data": v2_dict}
    parsed_wrapped = parse_character_card_json(
        json.dumps(wrapped_v2, ensure_ascii=False).encode("utf-8")
    )
    assert parsed_wrapped.spec_version == "v2"
    assert parsed_wrapped.name == char.name

    v3_dict = build_character_card_json(char, wb, spec_version="v3", creator_name="脚本作者")
    assert v3_dict["spec"] == "chara_card_v3"
    bom_bytes = b"\xef\xbb\xbf" + json.dumps(v3_dict, ensure_ascii=False).encode("utf-8")
    parsed_v3 = parse_character_card_json(bom_bytes)
    assert parsed_v3.spec_version == "v3"
    assert parsed_v3.name == char.name
    assert parsed_v3.world_book is not None
    assert parsed_v3.world_book.name == "雾都星象法典"


async def test_fallback_png_and_prologue_preview_xss_escaping() -> None:
    """兜底封面应为 512x682 PNG, 安全序言预览应对 HTML/脚本注入完成转义。"""
    fallback = await generate_fallback_card_png()
    with Image.open(io.BytesIO(fallback)) as img:
        assert img.format == "PNG"
        assert img.size == (FALLBACK_CARD_WIDTH, FALLBACK_CARD_HEIGHT)

    preview = CharacterInteractionService.preview_prologue(
        ProloguePreviewRequest(
            name='<script>alert("xss")</script>',
            tagline='副标题 "onmouseover=alert(1)',
            description="第一段\n<b>粗体</b>",
            first_message="<img src=x onerror=alert(1)>",
            tags=["<svg>", "暗夜"],
            theme="obsidian_amber",
        )
    )
    assert "<script>" not in preview.prologue_html
    assert "&lt;script&gt;" in preview.prologue_html
    assert "&lt;img src=x onerror=alert(1)&gt;" in preview.prologue_html
    assert preview.theme == "obsidian_amber"
    assert preview.plain_summary


# ---------------------------------------------------------------------------
# 2. 超大 / 损坏 / 无 chara 块 PNG 安全拦截
# ---------------------------------------------------------------------------


async def test_png_codec_blocks_missing_chara_corrupted_oversized_chunk_and_pixel_bomb() -> None:
    """验证缺 chara 块、非 PNG、截断帧、超 5 MB 文本块与超 MAX_IMAGE_PIXELS 均被拦截。"""
    # 无 chara / ccv3 块
    plain_png = _make_base_png(text_chunks={"Software": "PlainImage"})
    with pytest.raises(BadRequestException, match="ccv3 或 chara"):
        await parse_character_card_png(plain_png)

    # 非 PNG 魔数
    with pytest.raises(BadRequestException, match="合法的 PNG"):
        await parse_character_card_png(_make_jpeg_bytes())

    # 缺少 IEND 截断 PNG
    truncated = plain_png[:-12]
    with pytest.raises(BadRequestException, match=r"IEND|损坏|不完整"):
        await parse_character_card_png(truncated)

    # IDAT 损坏但 Chunk 结构完整
    ihdr_ok = struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0)
    corrupted_idat = (
        _PNG_MAGIC
        + _pack_png_chunk(b"IHDR", ihdr_ok)
        + _pack_png_chunk(b"IDAT", b"not-valid-zlib-stream")
        + _pack_png_chunk(b"IEND", b"")
    )
    with pytest.raises(BadRequestException, match=r"损坏|无法解析"):
        await parse_character_card_png(corrupted_idat)

    # 损坏的 Base64 chara 块
    bad_b64_png = _make_base_png(text_chunks={"chara": "!!!not-base64!!!"})
    with pytest.raises(BadRequestException, match="Base64"):
        await parse_character_card_png(bad_b64_png)

    # 文本块声明长度超过 5 MB 上限 (在解压前拦截)
    oversized_text_header = (
        _PNG_MAGIC
        + _pack_png_chunk(b"IHDR", ihdr_ok)
        + struct.pack(">I", MAX_TEXT_CHUNK_BYTES + 1)
        + b"tEXt"
        + b"chara\x00"
        + b"A" * 16
        + _pack_png_chunk(b"IEND", b"")
    )
    with pytest.raises(BadRequestException, match="5 MB"):
        await parse_character_card_png(oversized_text_header)

    # 像素总数超过 25_000_000 (30M: 介于 1x 与 2x 之间由显式宽*高检查拦截)
    medium_bomb = _make_bomb_png_header(6000, 5000)
    with (
        pytest.warns(Image.DecompressionBombWarning),
        pytest.raises(BadRequestException, match="像素超出安全上限"),
    ):
        await parse_character_card_png(medium_bomb)

    # 像素总数超过 2x MAX_IMAGE_PIXELS (100M: 触发 Pillow DecompressionBombError 拦截)
    huge_bomb = _make_bomb_png_header(10000, 10000)
    with pytest.raises(BadRequestException, match="像素超出安全上限"):
        await parse_character_card_png(huge_bomb)

    # 超 5 MB 裸 JSON 与非对象 JSON 拦截
    with pytest.raises(BadRequestException, match="5 MB"):
        parse_character_card_json(b"{" + b" " * (MAX_TEXT_CHUNK_BYTES + 1) + b"}")
    with pytest.raises(BadRequestException, match="顶层结构必须为对象"):
        parse_character_card_json(b'["not-an-object"]')


# ---------------------------------------------------------------------------
# 3. 导入含 character_book 的 PNG 单轨写入 WorldBook + WorldBookEntry
# ---------------------------------------------------------------------------


async def test_import_png_with_character_book_persists_single_track_world_book(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """导入含内嵌 character_book 的 PNG 应落库角色、封面并单轨写入 WorldBook 及词条表。"""
    storage = _patch_local_storage(monkeypatch, tmp_path)
    db = FakeCharacterDB()
    creator, profile = _make_user("世界观架构师")
    db.add_all([creator, profile])

    src_char, _ = _make_character(creator.id, name="霜华织梦者")
    src_wb = _make_world_book(creator.id, src_char.id)
    card_png = await export_character_card_png(
        _make_base_png(), src_char, src_wb, spec_version="v3", creator_name="世界观架构师"
    )

    result = await CharacterService.import_character_card(
        db,
        creator,
        raw_bytes=card_png,
        filename="frost_weaver.png",
        category="sci-fi",
        status="published",
    )

    assert result.spec_version == "v3"
    assert result.imported_world_book_id is not None
    assert result.imported_world_book_entries == 2
    assert result.character.name == "霜华织梦者"
    assert result.character.category == "sci-fi"
    assert result.character.avatar_url.startswith("/api/v1/upload/files/cards/")
    assert result.character.world_book_id == result.imported_world_book_id
    assert result.character.world_book_entry_count == 2

    # 校验封面二进制确实写入本地受控对象存储
    obj_key = result.character.avatar_url.removeprefix("/api/v1/upload/files/")
    saved_bytes, saved_mime = await storage.read_object_bytes(obj_key)
    assert saved_bytes == card_png
    assert saved_mime == "image/png"

    # 校验单轨 WorldBook + WorldBookEntry 记录与外键关联
    assert len(db.characters) == 1
    assert len(db.metrics) == 1
    assert len(db.world_books) == 1
    assert len(db.world_book_entries) == 2

    persisted_wb = db.world_books[0]
    assert persisted_wb.id == result.imported_world_book_id
    assert persisted_wb.character_id == db.characters[0].id
    assert persisted_wb.owner_user_id == creator.id
    assert persisted_wb.is_public is True
    assert persisted_wb.scan_depth == 8
    assert persisted_wb.token_budget == 3072
    assert persisted_wb.recursive_scan is True

    entries_by_title = {e.title: e for e in db.world_book_entries}
    assert set(entries_by_title) == {"黑曜钟楼", "暗金星约"}
    assert entries_by_title["黑曜钟楼"].world_book_id == persisted_wb.id
    assert entries_by_title["黑曜钟楼"].keys == ["钟楼", "观测室"]
    assert entries_by_title["黑曜钟楼"].secondary_keys == ["星盘"]
    assert entries_by_title["黑曜钟楼"].selective is True
    assert entries_by_title["黑曜钟楼"].token_count > 0
    assert entries_by_title["暗金星约"].constant is True
    assert entries_by_title["暗金星约"].position == "at_depth"
    assert entries_by_title["暗金星约"].depth == 2
    assert entries_by_title["暗金星约"].embedding is None


# ---------------------------------------------------------------------------
# 4. IDOR 防护与 banned 状态禁自助上架
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("hidden_status", ["draft", "private", "banned"])
async def test_idor_blocks_non_owner_view_export_and_comments(
    hidden_status: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """非本人访问 draft/private/banned 角色的详情、导出与评论必须统一抛出 NotFoundException。"""
    _patch_local_storage(monkeypatch, tmp_path)
    db = FakeCharacterDB()
    creator, creator_prof = _make_user("创作者本尊")
    outsider, outsider_prof = _make_user("越权访客")
    char, metrics = _make_character(creator.id, status=hidden_status)
    db.add_all([creator, creator_prof, outsider, outsider_prof, char, metrics])

    # 匿名与非本人均被 404 阻断
    for viewer in (None, outsider):
        with pytest.raises(NotFoundException):
            await CharacterService.get_character_detail(db, char.id, current_user=viewer)
        with pytest.raises(NotFoundException):
            await CharacterService.export_character_card(
                db, char.id, current_user=viewer, export_format="png"
            )
        with pytest.raises(NotFoundException):
            await CharacterService.export_character_card(
                db, char.id, current_user=viewer, export_format="json"
            )
        with pytest.raises(NotFoundException):
            await CharacterInteractionService.list_comments(db, char.id, current_user=viewer)

    # 创作者本人仍可查看与导出 (无头像自动生成 512x682 兜底底图)
    detail = await CharacterService.get_character_detail(
        db, char.id, current_user=creator, increment_views=False
    )
    assert detail.id == char.id
    assert detail.status == hidden_status

    png_bytes, media_type, filename = await CharacterService.export_character_card(
        db, char.id, current_user=creator, export_format="png", spec_version="v3"
    )
    assert media_type == "image/png"
    assert filename.endswith("_v3.png")
    parsed = await parse_character_card_png(png_bytes)
    assert parsed.name == char.name


async def test_banned_character_cannot_self_publish_and_valid_status_transitions() -> None:
    """被封禁角色严禁创作者自助恢复发布/切换状态; 正常草稿可合法上架与转私有。"""
    db = FakeCharacterDB()
    creator, creator_prof = _make_user("作者")
    outsider, outsider_prof = _make_user("他人")
    banned_char, banned_metrics = _make_character(creator.id, name="违规角色", status="banned")
    draft_char, draft_metrics = _make_character(creator.id, name="正常草稿", status="draft")
    db.add_all([
        creator, creator_prof, outsider, outsider_prof,
        banned_char, banned_metrics, draft_char, draft_metrics,
    ])

    for target_status in ("published", "draft", "private"):
        with pytest.raises(ForbiddenException, match="封禁"):
            await CharacterService.update_character_status(
                db,
                banned_char.id,
                creator,
                CharacterStatusUpdateRequest(status=target_status),
            )
    assert banned_char.status == "banned"

    # 非本人无权切换状态 (抛出 403)
    with pytest.raises(ForbiddenException):
        await CharacterService.update_character_status(
            db,
            draft_char.id,
            outsider,
            CharacterStatusUpdateRequest(status="published"),
        )

    # 创作者本人可将 draft 合法发布并记录 published_at, 随后切回 private
    published = await CharacterService.update_character_status(
        db, draft_char.id, creator, CharacterStatusUpdateRequest(status="published")
    )
    assert published.status == "published"
    assert published.published_at is not None

    privatized = await CharacterService.update_character_status(
        db, draft_char.id, creator, CharacterStatusUpdateRequest(status="private")
    )
    assert privatized.status == "private"
    assert privatized.published_at is not None


# ---------------------------------------------------------------------------
# 5. 互动计数 (点赞/收藏切换、评分新增与改分、禁止自关注、评论软删)
# ---------------------------------------------------------------------------


async def test_interactions_like_favorite_rating_follow_and_comments() -> None:
    """验证点赞/收藏原子切换、评分增改精确计数、禁止自关注及评论权限与计数。"""
    db = FakeCharacterDB()
    creator, creator_prof = _make_user("作者A")
    fan_a, fan_a_prof = _make_user("旅人甲")
    fan_b, fan_b_prof = _make_user("旅人乙")
    char, metrics = _make_character(creator.id, status="published")
    db.add_all([creator, creator_prof, fan_a, fan_a_prof, fan_b, fan_b_prof, char, metrics])

    # 点赞 -> 取消点赞
    like_on = await CharacterInteractionService.toggle_like(db, char.id, fan_a)
    assert like_on.is_liked is True
    assert like_on.like_count == 1
    assert like_on.hot_score > 0
    assert any("FOR UPDATE" in sql for sql in db.executed_sql)

    like_off = await CharacterInteractionService.toggle_like(db, char.id, fan_a)
    assert like_off.is_liked is False
    assert like_off.like_count == 0
    assert like_off.hot_score == 0.0

    # 收藏 -> 取消收藏
    fav_on = await CharacterInteractionService.toggle_favorite(db, char.id, fan_a)
    assert fav_on.is_favorited is True
    assert fav_on.favorite_count == 1
    fav_off = await CharacterInteractionService.toggle_favorite(db, char.id, fan_a)
    assert fav_off.is_favorited is False
    assert fav_off.favorite_count == 0

    # 评分新增与覆盖修改精确维护 rating_count / rating_sum / average_rating
    r1 = await CharacterInteractionService.rate_character(db, char.id, fan_a, 5)
    assert (r1.rating, r1.rating_count, r1.rating_sum, r1.average_rating) == (5, 1, 5, 5.0)

    r1_edit = await CharacterInteractionService.rate_character(db, char.id, fan_a, 3)
    assert (r1_edit.rating, r1_edit.rating_count, r1_edit.rating_sum, r1_edit.average_rating) == (
        3, 1, 3, 3.0
    )

    r2 = await CharacterInteractionService.rate_character(db, char.id, fan_b, 4)
    assert (r2.rating, r2.rating_count, r2.rating_sum, r2.average_rating) == (4, 2, 7, 3.5)

    r2_edit = await CharacterInteractionService.rate_character(db, char.id, fan_b, 5)
    assert (r2_edit.rating, r2_edit.rating_count, r2_edit.rating_sum, r2_edit.average_rating) == (
        5, 2, 8, 4.0
    )

    # 禁止自关注
    with pytest.raises(BadRequestException, match="不能关注自己"):
        await CharacterInteractionService.toggle_follow_creator(db, creator.id, creator)

    # 关注 -> 取消关注
    follow_on = await CharacterInteractionService.toggle_follow_creator(db, creator.id, fan_a)
    assert follow_on.is_following is True
    assert follow_on.follower_count == 1
    follow_off = await CharacterInteractionService.toggle_follow_creator(db, creator.id, fan_a)
    assert follow_off.is_following is False
    assert follow_off.follower_count == 0

    # 评论发表、回复、非作者越权删评拦截与作者/创作者软删
    root_cm = await CharacterInteractionService.create_comment(
        db, char.id, fan_a, CharacterCommentCreateRequest(content="设定非常细腻")
    )
    reply_cm = await CharacterInteractionService.create_comment(
        db,
        char.id,
        fan_b,
        CharacterCommentCreateRequest(content="深有同感", parent_id=root_cm.id),
    )
    assert metrics.comment_count == 2

    with pytest.raises(ForbiddenException):
        await CharacterInteractionService.delete_comment(db, char.id, root_cm.id, fan_b)

    del_res = await CharacterInteractionService.delete_comment(db, char.id, reply_cm.id, creator)
    assert del_res.deleted is True
    assert del_res.comment_count == 1


# ---------------------------------------------------------------------------
# 6. 打赏强校验 Idempotency-Key 并调用 WalletService.transfer_tip
# ---------------------------------------------------------------------------


async def test_tip_character_enforces_idempotency_key_and_calls_wallet_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证打赏路由强校验 Idempotency-Key、调用 WalletService.transfer_tip 且重放不重复加数。"""
    db = FakeCharacterDB()
    creator, creator_prof = _make_user("受赏创作者")
    fan, fan_prof = _make_user("打赏粉丝")
    char, metrics = _make_character(creator.id, status="published")
    db.add_all([creator, creator_prof, fan, fan_prof, char, metrics])

    mock_tip_data = TransferTipData(
        sender_tx_id=uuid.uuid4(),
        recipient_tx_id=uuid.uuid4(),
        currency="star",
        gross_amount=100,
        creator_net_amount=90,
        platform_fee=10,
        sender_balance_after=400,
        recipient_user_id=creator.id,
        player_xp_gained=10,
        creator_xp_gained=9,
    )
    transfer_mock = AsyncMock(return_value=mock_tip_data)
    monkeypatch.setattr(WalletService, "transfer_tip", transfer_mock)

    app = _build_test_app(db=db, current_user=fan)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        # 1) 缺失 Idempotency-Key 请求头 -> 400
        resp_missing = await client.post(
            f"/api/v1/characters/{char.id}/tip",
            json={"currency": "star", "amount": 100, "note": "加油"},
        )
        assert resp_missing.status_code == 400
        assert transfer_mock.await_count == 0

        # 2) 过短 Idempotency-Key -> 400
        resp_short = await client.post(
            f"/api/v1/characters/{char.id}/tip",
            headers={"Idempotency-Key": "short"},
            json={"currency": "star", "amount": 100},
        )
        assert resp_short.status_code == 400
        assert transfer_mock.await_count == 0

        # 3) 合法 Idempotency-Key -> 200 并透传 WalletService.transfer_tip
        idem_key = "tip-char-idem-0001"
        resp_ok = await client.post(
            f"/api/v1/characters/{char.id}/tip",
            headers={"Idempotency-Key": idem_key},
            json={"currency": "star", "amount": 100, "note": "写得太好了"},
        )
        assert resp_ok.status_code == 200
        body = resp_ok.json()
        assert body["code"] == 0
        assert body["data"]["character_id"] == str(char.id)
        assert body["data"]["tip"]["creator_net_amount"] == 90
        assert body["data"]["tip"]["platform_fee"] == 10
        assert body["data"]["tip_total_coins"] == 100
        assert metrics.tip_total_coins == 100

        assert transfer_mock.await_count == 1
        call_kwargs = transfer_mock.await_args.kwargs
        assert call_kwargs["sender_id"] == fan.id
        assert call_kwargs["idempotency_key"] == idem_key
        assert call_kwargs["commit"] is False
        tip_req = call_kwargs["request"]
        assert tip_req.recipient_user_id == creator.id
        assert tip_req.currency == "star"
        assert tip_req.amount == 100
        assert tip_req.reference_type == "character"
        assert tip_req.reference_id == str(char.id)

        # 4) 同 Idempotency-Key 重放 (已存在流水) 不重复累加 tip_total_coins
        db.add(
            WalletTransaction(
                id=mock_tip_data.sender_tx_id,
                user_id=fan.id,
                tx_type="tip_out",
                currency="star",
                amount=-100,
                balance_after=400,
                idempotency_key=idem_key,
                created_at=datetime.now(UTC),
            )
        )
        resp_replay = await client.post(
            f"/api/v1/characters/{char.id}/tip",
            headers={"Idempotency-Key": idem_key},
            json={"currency": "star", "amount": 100},
        )
        assert resp_replay.status_code == 200
        assert resp_replay.json()["data"]["tip_total_coins"] == 100
        assert metrics.tip_total_coins == 100

    # 5) 服务层空幂等键与禁止自赏校验
    with pytest.raises(BadRequestException, match="Idempotency-Key"):
        await CharacterInteractionService.tip_character(
            db, char.id, fan, CharacterTipRequest(currency="star", amount=50), "   "
        )
    with pytest.raises(BadRequestException, match="不能给自己"):
        await CharacterInteractionService.tip_character(
            db, char.id, creator, CharacterTipRequest(currency="star", amount=50), "tip-self-0001"
        )


# ---------------------------------------------------------------------------
# 7. 上传代理魔数拦截 (拒 SVG/脚本、收 PNG/JPEG/WEBP)、超体积拦截与路径遍历阻断
# ---------------------------------------------------------------------------


async def test_upload_proxy_magic_validation_size_limit_and_path_traversal_guard(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """验证上传代理仅放行 PNG/JPEG/WEBP、拦截 SVG/脚本与超体积, 读取端阻断路径遍历。"""
    _patch_local_storage(monkeypatch, tmp_path, max_upload_mb=1)
    db = FakeCharacterDB()
    user, prof = _make_user("上传测试用户")
    db.add_all([user, prof])
    app = _build_test_app(db=db, current_user=user)

    async with httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        # 1) 接受 PNG / JPEG / WEBP 并通过受控代理路径可读回
        valid_cases = [
            ("avatar.png", _make_base_png(), "image/png"),
            ("banner.jpg", _make_jpeg_bytes(), "image/jpeg"),
            ("cover.webp", _make_webp_bytes(), "image/webp"),
        ]
        for fname, payload, expected_mime in valid_cases:
            up = await client.post(
                "/api/v1/upload/image",
                data={"folder": "avatars"},
                files={"file": (fname, payload, expected_mime)},
            )
            assert up.status_code == 200
            data = up.json()["data"]
            assert data["content_type"] == expected_mime
            assert data["size_bytes"] == len(payload)
            assert data["sha256"] == hashlib.sha256(payload).hexdigest()
            assert data["url"].startswith("/api/v1/upload/files/avatars/")

            fetched = await client.get(data["url"])
            assert fetched.status_code == 200
            assert fetched.content == payload
            assert fetched.headers["content-type"] == expected_mime
            assert fetched.headers["x-content-type-options"] == "nosniff"

        # 2) 拦截伪装为 PNG 的 SVG 与 HTML/JS 脚本载荷
        svg_payload = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
        resp_svg = await client.post(
            "/api/v1/upload/image",
            data={"folder": "avatars"},
            files={"file": ("evil.png", svg_payload, "image/png")},
        )
        assert resp_svg.status_code == 400

        script_payload = b"<!DOCTYPE html><script>fetch('/steal')</script>"
        resp_script = await client.post(
            "/api/v1/upload/image",
            data={"folder": "avatars"},
            files={"file": ("shell.jpg", script_payload, "image/jpeg")},
        )
        assert resp_script.status_code == 400

        # 3) 拦截超过 MAX_UPLOAD_SIZE_MB (1 MB) 的超体积载荷
        oversized_png = _PNG_MAGIC + b"\x00" * (1024 * 1024)
        resp_big = await client.post(
            "/api/v1/upload/image",
            data={"folder": "avatars"},
            files={"file": ("huge.png", oversized_png, "image/png")},
        )
        assert resp_big.status_code == 400
        assert "超过大小限制" in resp_big.json()["message"]

        # 4) 阻断目录穿越、反斜杠、非法目录与双点段名
        traversal_paths = [
            "/api/v1/upload/files/avatars/..%2F..%2Fetc%2Fpasswd",
            "/api/v1/upload/files/avatars/sub%5C..%5Csecret.png",
            "/api/v1/upload/files/etc/passwd",
            "/api/v1/upload/files/avatars/..hidden.png",
            "/api/v1/upload/files/avatars/a:b.png",
        ]
        for bad_url in traversal_paths:
            resp_bad = await client.get(bad_url)
            assert resp_bad.status_code == 400, f"应阻断路径遍历请求: {bad_url}"

        # 5) 合法格式但不存在的文件返回 404
        resp_missing = await client.get("/api/v1/upload/files/avatars/nonexistent1234.png")
        assert resp_missing.status_code == 404


async def test_character_http_routes_prologue_preview_and_export_headers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """验证 /prologue/preview 静态路由与 /{id}/export 防 IDOR 和 RFC 5987 下载头。"""
    _patch_local_storage(monkeypatch, tmp_path)
    db = FakeCharacterDB()
    creator, creator_prof = _make_user("路由作者")
    outsider, outsider_prof = _make_user("路由访客")
    pub_char, pub_metrics = _make_character(creator.id, name="星穹守望者", status="published")
    priv_char, priv_metrics = _make_character(creator.id, name="私密设定", status="private")
    db.add_all([
        creator, creator_prof, outsider, outsider_prof,
        pub_char, pub_metrics, priv_char, priv_metrics,
    ])

    app = _build_test_app(db=db, current_user=outsider)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        # 静态路由 /prologue/preview 不被 /{character_id} 遮蔽
        resp_prev = await client.post(
            "/api/v1/characters/prologue/preview",
            json={"name": "星穹<script>", "tagline": "夜幕降临"},
        )
        assert resp_prev.status_code == 200
        assert "&lt;script&gt;" in resp_prev.json()["data"]["prologue_html"]

        # 公开角色导出成功并返回 RFC 5987 UTF-8 文件名与 nosniff 安全头
        resp_exp = await client.get(
            f"/api/v1/characters/{pub_char.id}/export",
            params={"format": "png", "spec": "v3"},
        )
        assert resp_exp.status_code == 200
        assert resp_exp.headers["content-type"] == "image/png"
        assert resp_exp.headers["x-content-type-options"] == "nosniff"
        assert "filename*=UTF-8''" in resp_exp.headers["content-disposition"]
        parsed = await parse_character_card_png(resp_exp.content)
        assert parsed.name == "星穹守望者"

        # 私有角色非本人导出返回 404 (IDOR 阻断)
        resp_idor = await client.get(f"/api/v1/characters/{priv_char.id}/export")
        assert resp_idor.status_code == 404


async def test_character_crud_ownership_json_import_and_draft_interaction_guard() -> None:
    """验证创建/更新/软删权限边界、JSON 角色卡导入与未发布角色拒绝互动保护。"""
    db = FakeCharacterDB()
    creator, creator_prof = _make_user("工坊创作者")
    outsider, outsider_prof = _make_user("旁观者")
    db.add_all([creator, creator_prof, outsider, outsider_prof])

    created = await CharacterService.create_character(
        db,
        creator,
        CharacterCreateRequest(
            name="深渊记录者",
            tagline="掌管遗忘书馆的守夜人",
            tags=["奇幻", "奇幻", "  悬疑  "],
            status="draft",
        ),
    )
    assert created.status == "draft"
    assert created.tags == ["奇幻", "悬疑"]
    assert created.metrics.like_count == 0

    # 未发布角色拒绝点赞/收藏/评分/评论/打赏 (统一 404)
    with pytest.raises(NotFoundException):
        await CharacterInteractionService.toggle_like(db, created.id, outsider)
    with pytest.raises(NotFoundException):
        await CharacterInteractionService.rate_character(db, created.id, outsider, 5)
    with pytest.raises(NotFoundException):
        await CharacterInteractionService.create_comment(
            db, created.id, outsider, CharacterCommentCreateRequest(content="试探评论")
        )

    # 非本人无权更新或软删 (403)
    with pytest.raises(ForbiddenException):
        await CharacterService.update_character(
            db, created.id, outsider, CharacterUpdateRequest(name="恶意篡改")
        )
    with pytest.raises(ForbiddenException):
        await CharacterService.delete_character(db, created.id, outsider)

    # 本人更新并软删后无法再次加载
    updated = await CharacterService.update_character(
        db, created.id, creator, CharacterUpdateRequest(tagline="新版副标题")
    )
    assert updated.tagline == "新版副标题"
    deleted = await CharacterService.delete_character(db, created.id, creator)
    assert deleted.deleted is True
    with pytest.raises(NotFoundException):
        await CharacterService.get_character_detail(db, created.id, current_user=creator)

    # JSON 角色卡含内嵌世界书导入与非法文件拦截
    raw_json = json.dumps(
        {
            "spec": "chara_card_v3",
            "spec_version": "3.0",
            "data": {
                "name": "青铜机械师",
                "first_mes": "齿轮已上紧发条。",
                "character_book": {
                    "name": "蒸汽工坊",
                    "entries": [{"keys": ["齿轮"], "content": "黄铜核心动力源", "enabled": True}],
                },
            },
        },
        ensure_ascii=False,
    ).encode("utf-8")
    imported = await CharacterService.import_character_card(
        db, creator, raw_bytes=raw_json, filename="clockwork.json", status="draft"
    )
    assert imported.character.name == "青铜机械师"
    assert imported.imported_world_book_id is not None
    assert imported.imported_world_book_entries == 1

    with pytest.raises(BadRequestException, match="PNG 或 JSON"):
        await CharacterService.import_character_card(
            db, creator, raw_bytes=b"plain-text-not-card", filename="note.txt"
        )

