"""角色市场、创作者工坊与 SillyTavern 角色卡导入导出领域服务。

严格落实防 IDOR 越权校验、封禁状态禁自助上架与单轨世界书落库;
点赞、收藏、评分、关注、评论、打赏与序言预览能力由 ``CharacterInteractionService`` 承载。

Usage:
    from app.services.character_service import CharacterService
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections import Counter
from datetime import UTC, datetime
from typing import Any, Final, Literal, cast

from sqlalchemy import Float, case, desc, func, or_, select
from sqlalchemy import cast as sa_cast
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.sql.elements import ColumnElement

from app.core.errors import (
    BadRequestException,
    ForbiddenException,
    NotFoundException,
    UnauthorizedException,
)
from app.core.response import PaginatedData
from app.core.storage import get_storage_client
from app.models.character import (
    Character,
    CharacterFollow,
    CharacterInteraction,
    CharacterMetrics,
)
from app.models.user import User, UserProfile
from app.models.world_book import WorldBook, WorldBookEntry
from app.schemas import character as sc
from app.services.card_codec_service import (
    build_character_card_json,
    export_character_card_png,
    generate_fallback_card_png,
    parse_character_card_json,
    parse_character_card_png,
)
from app.services.character_interaction_service import (
    build_metrics_dto,
    calc_hot_score,
    count_creator_followers,
    load_active_character,
    load_user_profiles,
    load_viewable_character,
    lock_character_metrics,
    new_character_metrics,
)

_PNG_MAGIC: Final[bytes] = b"\x89PNG\r\n\x1a\n"
_UPLOAD_PROXY_PREFIX: Final[str] = "/api/v1/upload/files/"
_SAFE_FILENAME_RE: Final[re.Pattern[str]] = re.compile(r"[^\w\u4e00-\u9fff-]+")
_DETAIL_SCALAR_FIELDS: Final[tuple[str, ...]] = (
    "id", "creator_id", "name", "tagline", "category", "avatar_url", "banner_url", "description",
    "personality", "scenario", "first_message", "example_dialogues", "system_prompt",
    "post_history_instructions", "creator_notes", "prologue_html", "character_version",
    "spec_version", "is_nsfw", "status", "review_note", "source_card_sha256",
    "published_at", "created_at", "updated_at",
)


async def _load_owned(db: AsyncSession, character_id: uuid.UUID, current_user: User) -> Character:
    """加载创作者自有未删除角色卡, 越权修改抛出 403。"""
    char = await load_active_character(db, character_id)
    if char.creator_id != current_user.id:
        raise ForbiddenException("无权操作他人的角色卡")
    return char


async def _assemble_detail(
    db: AsyncSession, char: Character, metrics: CharacterMetrics | None, current_user: User | None
) -> sc.CharacterDetailData:
    """装配完整角色详情 (指标、创作者真实粉丝数、访问者互动态与绑定世界书摘要)。"""
    creator_prof = (await load_user_profiles(db, {char.creator_id})).get(char.creator_id)
    follower_count = await count_creator_followers(db, char.creator_id)
    is_liked, is_favorited, is_following, user_rating = False, False, False, None

    if current_user is not None:
        i_stmt = select(CharacterInteraction).where(
            CharacterInteraction.user_id == current_user.id,
            CharacterInteraction.character_id == char.id,
        )
        if (inter := (await db.execute(i_stmt)).scalar_one_or_none()) is not None:
            is_liked, is_favorited, user_rating = inter.is_liked, inter.is_favorited, inter.rating
        if current_user.id != char.creator_id:
            f_stmt = select(CharacterFollow.id).where(
                CharacterFollow.follower_id == current_user.id,
                CharacterFollow.creator_id == char.creator_id,
            )
            is_following = (await db.execute(f_stmt)).scalar_one_or_none() is not None

    wb_stmt = (
        select(WorldBook.id).where(WorldBook.character_id == char.id)
        .order_by(WorldBook.created_at.desc()).limit(1)
    )
    wb_id = (await db.execute(wb_stmt)).scalar_one_or_none()
    wb_count = 0
    if wb_id is not None:
        c_stmt = select(func.count(WorldBookEntry.id)).where(WorldBookEntry.world_book_id == wb_id)
        wb_count = int((await db.execute(c_stmt)).scalar_one() or 0)

    setting_char_count = sum(
        len((getattr(char, col, "") or "").strip())
        for col in (
            "description", "personality", "scenario", "first_message",
            "example_dialogues", "system_prompt", "post_history_instructions",
        )
    ) + sum(len((g or "").strip()) for g in (char.alternate_greetings or []))
    payload: dict[str, Any] = {name: getattr(char, name) for name in _DETAIL_SCALAR_FIELDS}
    payload.update(
        alternate_greetings=list(char.alternate_greetings or []),
        tags=list(char.tags or []),
        extensions=dict(char.extensions or {}),
        creator=sc.CharacterCreatorSummary(
            user_id=char.creator_id,
            username=creator_prof.username if creator_prof is not None else "未知创作者",
            avatar_url=creator_prof.avatar_url if creator_prof is not None else "",
            creator_level=creator_prof.creator_level if creator_prof is not None else 1,
            follower_count=follower_count,
        ),
        metrics=build_metrics_dto(metrics), is_liked=is_liked, is_favorited=is_favorited,
        rating=user_rating, is_following_creator=is_following,
        world_book_id=wb_id, world_book_entry_count=wb_count,
        setting_char_count=setting_char_count,
    )
    return sc.CharacterDetailData.model_validate(payload)


async def _persist_world_book(
    db: AsyncSession, *, owner_user_id: uuid.UUID, character_id: uuid.UUID,
    parsed_wb: sc.ParsedWorldBook, is_public: bool,
) -> tuple[uuid.UUID, int]:
    """将角色卡内嵌 character_book 落入单轨 world_books 与 world_book_entries 表。"""
    now = datetime.now(UTC)
    wb = WorldBook(
        id=uuid.uuid4(), owner_user_id=owner_user_id, character_id=character_id,
        name=parsed_wb.name, description=parsed_wb.description, is_public=is_public,
        scan_depth=parsed_wb.scan_depth, token_budget=parsed_wb.token_budget,
        recursive_scan=parsed_wb.recursive_scan, max_recursion_depth=parsed_wb.max_recursion_depth,
        version=1, created_at=now, updated_at=now,
    )
    db.add(wb)
    await db.flush()
    entries = [
        WorldBookEntry(
            id=uuid.uuid4(), world_book_id=wb.id, title=entry.title, keys=list(entry.keys),
            secondary_keys=list(entry.secondary_keys), selective=entry.selective,
            selective_logic=entry.selective_logic, content=entry.content,
            content_digest=hashlib.sha256(entry.content.encode("utf-8")).hexdigest(),
            constant=entry.constant, enabled=entry.enabled, insertion_order=entry.insertion_order,
            position=entry.position, depth=entry.depth,
            token_count=(
                max(1, len(entry.content.strip().encode("utf-8")) // 3)
                if entry.content.strip()
                else 0
            ),
            embedding=None, created_at=now, updated_at=now,
        )
        for entry in parsed_wb.entries
    ]
    if entries:
        db.add_all(entries)
        await db.flush()
    return wb.id, len(entries)


class CharacterService:
    """角色市场、创作者工坊与角色卡编解码导入导出领域服务。"""

    @staticmethod
    async def get_market_summary(db: AsyncSession) -> sc.CharacterMarketSummaryData:
        """实时聚合公开角色广场的剧情/绅士分区计数与热门标签 Top 12。"""
        rows = (
            await db.execute(
                select(Character.is_nsfw, Character.tags).where(Character.status == "published")
            )
        ).all()
        story_count, nsfw_count = 0, 0
        tag_counter: Counter[str] = Counter()
        for is_nsfw, tags in rows:
            if is_nsfw:
                nsfw_count += 1
            else:
                story_count += 1
            if isinstance(tags, list):
                for raw_tag in tags:
                    if isinstance(raw_tag, str) and (cleaned := raw_tag.strip()):
                        tag_counter[cleaned] += 1
        hot_tags = [
            sc.CharacterHotTagItem(tag=t, count=cnt)
            for t, cnt in tag_counter.most_common(12)
        ]
        return sc.CharacterMarketSummaryData(
            story_count=story_count,
            nsfw_count=nsfw_count,
            total_count=story_count + nsfw_count,
            hot_tags=hot_tags,
        )

    @staticmethod
    async def list_characters(
        db: AsyncSession, *, current_user: User | None = None, keyword: str | None = None,
        category: str | None = None, is_nsfw: bool | None = None,
        include_tags: list[str] | None = None, exclude_tags: list[str] | None = None,
        sort: sc.CharacterSort = "hot", creator_id: uuid.UUID | None = None,
        creator_name: str | None = None, character_id: uuid.UUID | None = None,
        only_following: bool = False, only_favorited: bool = False,
        mine: bool = False, page: int = 1, page_size: int = 20,
    ) -> PaginatedData[sc.CharacterListItem]:
        """分页检索角色市场或本人创作者工坊, 支持分区、收藏、三态标签筛选与多维排序。"""
        filters: list[ColumnElement[bool]] = []
        if mine:
            if current_user is None:
                raise UnauthorizedException("查看本人角色列表需要登录")
            filters.extend([Character.creator_id == current_user.id, Character.status != "deleted"])
        else:
            filters.append(Character.status == "published")
            if creator_id is not None:
                filters.append(Character.creator_id == creator_id)

        if character_id is not None:
            filters.append(Character.id == character_id)
        if is_nsfw is not None:
            filters.append(Character.is_nsfw.is_(is_nsfw))

        if creator_name and creator_name.strip():
            esc_cn = (
                creator_name.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            )
            c_stmt = select(UserProfile.user_id).where(
                UserProfile.username.ilike(f"%{esc_cn}%", escape="\\")
            )
            matched_creators = list((await db.execute(c_stmt)).scalars().all())
            if not matched_creators:
                return PaginatedData[sc.CharacterListItem](
                    items=[], total=0, page=page, page_size=page_size, has_more=False
                )
            filters.append(Character.creator_id.in_(matched_creators))

        if only_favorited:
            if current_user is None:
                raise UnauthorizedException("按我的收藏筛选需要登录")
            fav_stmt = select(CharacterInteraction.character_id).where(
                CharacterInteraction.user_id == current_user.id,
                CharacterInteraction.is_favorited.is_(True),
            )
            if not (fav_ids := list((await db.execute(fav_stmt)).scalars().all())):
                return PaginatedData[sc.CharacterListItem](
                    items=[], total=0, page=page, page_size=page_size, has_more=False
                )
            filters.append(Character.id.in_(fav_ids))

        if only_following:
            if current_user is None:
                raise UnauthorizedException("按已关注创作者筛选需要登录")
            f_stmt = select(CharacterFollow.creator_id).where(
                CharacterFollow.follower_id == current_user.id
            )
            if not (followed_ids := list((await db.execute(f_stmt)).scalars().all())):
                return PaginatedData[sc.CharacterListItem](
                    items=[], total=0, page=page, page_size=page_size, has_more=False
                )
            filters.append(Character.creator_id.in_(followed_ids))

        if category and category.strip():
            filters.append(Character.category == category.strip())
        if keyword and keyword.strip():
            esc_kw = keyword.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pat = f"%{esc_kw}%"
            filters.append(
                or_(
                    Character.name.ilike(pat, escape="\\"),
                    Character.tagline.ilike(pat, escape="\\"),
                    Character.description.ilike(pat, escape="\\"),
                )
            )
        filters.extend(Character.tags.contains([t]) for t in (include_tags or []))
        filters.extend(~Character.tags.contains([t]) for t in (exclude_tags or []))

        total = int(
            (await db.execute(select(func.count(Character.id)).where(*filters))).scalar_one() or 0
        )
        avg_expr = case(
            (
                func.coalesce(CharacterMetrics.rating_count, 0) > 0,
                sa_cast(CharacterMetrics.rating_sum, Float) / CharacterMetrics.rating_count,
            ),
            else_=0.0,
        )
        trend_expr = (
            func.coalesce(CharacterMetrics.message_count, 0) * 2
            + func.coalesce(CharacterMetrics.like_count, 0) * 5
            + func.coalesce(CharacterMetrics.favorite_count, 0) * 8
        )
        order_map: dict[sc.CharacterSort, tuple[ColumnElement[Any], ...]] = {
            "hot": (
                desc(func.coalesce(CharacterMetrics.hot_score, 0.0)), desc(Character.created_at)
            ),
            "trend": (desc(trend_expr), desc(Character.updated_at)),
            "latest": (desc(Character.created_at), desc(Character.id)),
            "rating": (
                desc(avg_expr), desc(func.coalesce(CharacterMetrics.rating_count, 0)),
                desc(Character.created_at),
            ),
            "chats": (
                desc(func.coalesce(CharacterMetrics.chat_count, 0)), desc(Character.created_at)
            ),
            "random": (func.random(),),
        }
        stmt = (
            select(Character)
            .outerjoin(CharacterMetrics, CharacterMetrics.character_id == Character.id)
            .options(selectinload(Character.metrics))
            .where(*filters).order_by(*order_map[sort])
            .offset((page - 1) * page_size).limit(page_size)
        )
        rows = list((await db.execute(stmt)).scalars().all())
        profiles = await load_user_profiles(db, {r.creator_id for r in rows})
        items: list[sc.CharacterListItem] = []
        for row in rows:
            prof = profiles.get(row.creator_id)
            items.append(
                sc.CharacterListItem(
                    id=row.id, creator_id=row.creator_id,
                    creator_name=prof.username if prof is not None else "未知创作者",
                    creator_avatar_url=prof.avatar_url if prof is not None else "",
                    name=row.name, tagline=row.tagline, category=row.category,
                    avatar_url=row.avatar_url, tags=list(row.tags or []),
                    spec_version=cast(sc.CharacterSpecVersion, row.spec_version),
                    is_nsfw=row.is_nsfw, status=cast(sc.CharacterStatus, row.status),
                    metrics=build_metrics_dto(row.metrics), published_at=row.published_at,
                    created_at=row.created_at, updated_at=row.updated_at,
                )
            )
        return PaginatedData[sc.CharacterListItem](
            items=items, total=total, page=page, page_size=page_size,
            has_more=(page * page_size) < total,
        )

    @staticmethod
    async def get_character_detail(
        db: AsyncSession, character_id: uuid.UUID, *,
        current_user: User | None = None, increment_views: bool = True,
    ) -> sc.CharacterDetailData:
        """查询角色详情 (防 IDOR 越权) 并按需累加浏览量与刷新热度分。"""
        char = await load_viewable_character(db, character_id, current_user)
        metrics = char.metrics
        if increment_views:
            metrics = await lock_character_metrics(db, char.id)
            metrics.view_count += 1
            metrics.hot_score = calc_hot_score(metrics)
            await db.flush()
            await db.commit()
        return await _assemble_detail(db, char, metrics, current_user)

    @staticmethod
    async def create_character(
        db: AsyncSession, creator: User, request: sc.CharacterCreateRequest
    ) -> sc.CharacterDetailData:
        """创作者新建角色卡并同步初始化 CharacterMetrics 指标行。"""
        now = datetime.now(UTC)
        char = Character(
            id=uuid.uuid4(), creator_id=creator.id, review_note="", source_card_sha256="",
            published_at=now if request.status == "published" else None,
            created_at=now, updated_at=now, **request.model_dump(),
        )
        metrics = new_character_metrics(char.id, now)
        char.metrics = metrics
        db.add_all([char, metrics])
        await db.flush()
        await db.commit()
        return await _assemble_detail(db, char, metrics, creator)

    @staticmethod
    async def update_character(
        db: AsyncSession, character_id: uuid.UUID, current_user: User,
        request: sc.CharacterUpdateRequest,
    ) -> sc.CharacterDetailData:
        """创作者局部更新自有角色卡信息。"""
        char = await _load_owned(db, character_id, current_user)
        for field_name, value in request.model_dump(exclude_unset=True).items():
            if value is not None:
                setattr(char, field_name, value)
        char.updated_at = datetime.now(UTC)
        await db.flush()
        await db.commit()
        return await _assemble_detail(db, char, char.metrics, current_user)

    @staticmethod
    async def update_character_status(
        db: AsyncSession, character_id: uuid.UUID, current_user: User,
        request: sc.CharacterStatusUpdateRequest,
    ) -> sc.CharacterDetailData:
        """在 draft / published / private 间合法切换状态, 被封禁时严禁自助上架。"""
        char = await _load_owned(db, character_id, current_user)
        if char.status == "banned":
            raise ForbiddenException("该角色卡已被封禁, 禁止创作者自助恢复发布")
        now = datetime.now(UTC)
        char.status = request.status
        if request.status == "published" and char.published_at is None:
            char.published_at = now
        char.updated_at = now
        await db.flush()
        await db.commit()
        return await _assemble_detail(db, char, char.metrics, current_user)

    @staticmethod
    async def delete_character(
        db: AsyncSession, character_id: uuid.UUID, current_user: User
    ) -> sc.CharacterDeleteData:
        """创作者软删除自有角色卡 (status 置为 deleted)。"""
        char = await _load_owned(db, character_id, current_user)
        char.status = "deleted"
        char.updated_at = datetime.now(UTC)
        await db.flush()
        await db.commit()
        return sc.CharacterDeleteData(character_id=char.id, deleted=True)

    @staticmethod
    async def import_character_card(
        db: AsyncSession, current_user: User, *, raw_bytes: bytes, filename: str = "",
        category: str = "fantasy", is_nsfw: bool = False,
        status: sc.CreatorEditableStatus = "draft",
    ) -> sc.CharacterImportData:
        """解析 SillyTavern PNG/JSON 角色卡, 存封面并将内嵌世界书落入单轨世界书表。"""
        if not raw_bytes:
            raise BadRequestException("导入文件内容不能为空")
        avatar_url = ""
        if raw_bytes.startswith(_PNG_MAGIC):
            parsed = await parse_character_card_png(raw_bytes)
            object_key, _, _ = await get_storage_client().save_image_bytes(
                raw_bytes, folder="cards"
            )
            avatar_url = f"{_UPLOAD_PROXY_PREFIX}{object_key}"
        elif filename.lower().endswith(".json") or raw_bytes.lstrip(
            b"\xef\xbb\xbf \t\r\n"
        ).startswith(b"{"):
            parsed = parse_character_card_json(raw_bytes)
        else:
            raise BadRequestException("仅支持导入 SillyTavern PNG 或 JSON 格式角色卡")

        now = datetime.now(UTC)
        char = Character(
            id=uuid.uuid4(), creator_id=current_user.id,
            category=(category.strip() or "fantasy")[:32], avatar_url=avatar_url,
            banner_url="", prologue_html="", review_note="",
            is_nsfw=is_nsfw, status=status,
            published_at=now if status == "published" else None,
            source_card_sha256=parsed.source_sha256, created_at=now, updated_at=now,
            **parsed.model_dump(exclude={"creator", "world_book", "source_sha256"}),
        )
        metrics = new_character_metrics(char.id, now)
        char.metrics = metrics
        db.add_all([char, metrics])
        await db.flush()

        wb_id, wb_entries = None, 0
        if parsed.world_book is not None:
            wb_id, wb_entries = await _persist_world_book(
                db, owner_user_id=current_user.id, character_id=char.id,
                parsed_wb=parsed.world_book, is_public=(status == "published"),
            )
        await db.commit()
        return sc.CharacterImportData(
            character=await _assemble_detail(db, char, metrics, current_user),
            imported_world_book_id=wb_id, imported_world_book_entries=wb_entries,
            spec_version=parsed.spec_version,
        )

    @staticmethod
    async def export_character_card(
        db: AsyncSession, character_id: uuid.UUID, *, current_user: User | None = None,
        export_format: sc.CharacterExportFormat = "png", spec_version: Literal["v2", "v3"] = "v3",
    ) -> tuple[bytes, str, str]:
        """防 IDOR 导出角色卡 (PNG 无损嵌入元数据+世界书, 无封面自动生成 512x682 暗夜底图)。"""
        char = await load_viewable_character(db, character_id, current_user)
        wb_stmt = (
            select(WorldBook).options(selectinload(WorldBook.entries))
            .where(WorldBook.character_id == char.id)
            .order_by(WorldBook.created_at.desc()).limit(1)
        )
        world_book = (await db.execute(wb_stmt)).scalar_one_or_none()
        prof = (await load_user_profiles(db, {char.creator_id})).get(char.creator_id)
        creator_name = prof.username if prof is not None else ""
        cleaned_name = _SAFE_FILENAME_RE.sub("_", char.name.strip()).strip("_")
        stem = (cleaned_name or f"character_{char.id.hex[:8]}")[:64]

        if export_format == "json":
            payload = build_character_card_json(
                char, world_book, spec_version=spec_version, creator_name=creator_name
            )
            return (
                json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
                "application/json; charset=utf-8",
                f"{stem}_{spec_version}.json",
            )

        base_image: bytes | None = None
        if char.avatar_url.startswith(_UPLOAD_PROXY_PREFIX):
            try:
                base_image, _ = await get_storage_client().read_object_bytes(
                    char.avatar_url.removeprefix(_UPLOAD_PROXY_PREFIX)
                )
            except NotFoundException:
                base_image = None
        if not base_image:
            base_image = await generate_fallback_card_png()
        png_bytes = await export_character_card_png(
            base_image, char, world_book, spec_version=spec_version, creator_name=creator_name
        )
        return png_bytes, "image/png", f"{stem}_{spec_version}.png"


__all__ = ["CharacterService"]
