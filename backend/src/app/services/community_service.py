"""社区榜单、创作者公开主页、题材标签专题与公开系统预设广场聚合领域服务。

全部指标均实时从 PostgreSQL 业务表聚合计算, 严禁硬编码静态假榜单数据。

Usage:
    from app.services.community_service import CommunityService
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import cast

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import NotFoundException
from app.models.character import Character, CharacterFollow, CharacterMetrics
from app.models.tavern import TavernPreset
from app.models.user import User, UserProfile
from app.schemas import character as sc_char
from app.schemas import community as sc
from app.schemas.tavern import TavernPresetData
from app.services.character_interaction_service import (
    build_metrics_dto,
    count_creator_followers,
    load_user_profiles,
)


def _to_char_list_item(
    row: Character,
    profiles: dict[uuid.UUID, UserProfile],
) -> sc_char.CharacterListItem:
    """将 Character ORM 实体与创作者档案映射为列表项 DTO。"""
    prof = profiles.get(row.creator_id)
    return sc_char.CharacterListItem(
        id=row.id,
        creator_id=row.creator_id,
        creator_name=prof.username if prof is not None else "未知创作者",
        creator_avatar_url=prof.avatar_url if prof is not None else "",
        name=row.name,
        tagline=row.tagline,
        category=row.category,
        avatar_url=row.avatar_url,
        tags=list(row.tags or []),
        spec_version=cast(sc_char.CharacterSpecVersion, row.spec_version),
        is_nsfw=row.is_nsfw,
        status=cast(sc_char.CharacterStatus, row.status),
        metrics=build_metrics_dto(row.metrics),
        published_at=row.published_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class CommunityService:
    """社区榜单、创作者主页、题材专题与公开系统预设聚合服务。"""

    @staticmethod
    async def get_leaderboards(
        db: AsyncSession,
        *,
        period: sc.LeaderboardPeriod = "all",
        limit: int = 12,
    ) -> sc.CommunityLeaderboardsData:
        """实时聚合角色热度榜、畅聊榜与创作者综合影响力榜。"""
        now = datetime.now(UTC)
        filters = [Character.status == "published"]
        if period == "week":
            filters.append(Character.updated_at >= now - timedelta(days=7))
        elif period == "month":
            filters.append(Character.updated_at >= now - timedelta(days=30))

        base_stmt = (
            select(Character)
            .outerjoin(CharacterMetrics, CharacterMetrics.character_id == Character.id)
            .options(selectinload(Character.metrics))
            .where(*filters)
        )
        hot_rows = list(
            (
                await db.execute(
                    base_stmt.order_by(
                        desc(func.coalesce(CharacterMetrics.hot_score, 0.0)),
                        desc(Character.created_at),
                    ).limit(limit)
                )
            ).scalars().all()
        )
        chat_rows = list(
            (
                await db.execute(
                    base_stmt.order_by(
                        desc(func.coalesce(CharacterMetrics.chat_count, 0)),
                        desc(func.coalesce(CharacterMetrics.message_count, 0)),
                    ).limit(limit)
                )
            ).scalars().all()
        )

        # 聚合所有公开角色以构建创作者榜单
        all_pub_rows = list((await db.execute(base_stmt)).scalars().all())
        creator_ids = {r.creator_id for r in all_pub_rows} | {
            r.creator_id for r in hot_rows
        } | {r.creator_id for r in chat_rows}
        profiles = await load_user_profiles(db, creator_ids)

        follower_counts: dict[uuid.UUID, int] = {}
        if creator_ids:
            f_rows = (
                await db.execute(
                    select(CharacterFollow.creator_id, func.count(CharacterFollow.id))
                    .where(CharacterFollow.creator_id.in_(creator_ids))
                    .group_by(CharacterFollow.creator_id)
                )
            ).all()
            follower_counts = {cid: int(cnt or 0) for cid, cnt in f_rows}

        agg_chars: dict[uuid.UUID, list[Character]] = defaultdict(list)
        for row in all_pub_rows:
            agg_chars[row.creator_id].append(row)

        creator_items: list[sc.CreatorLeaderboardItem] = []
        for cid, chars in agg_chars.items():
            prof = profiles.get(cid)
            total_chats = sum(int(c.metrics.chat_count) if c.metrics else 0 for c in chars)
            total_tips = sum(int(c.metrics.tip_total_coins) if c.metrics else 0 for c in chars)
            hot_sum = sum(float(c.metrics.hot_score) if c.metrics else 0.0 for c in chars)
            creator_items.append(
                sc.CreatorLeaderboardItem(
                    user_id=cid,
                    username=prof.username if prof is not None else "未知创作者",
                    avatar_url=prof.avatar_url if prof is not None else "",
                    bio=prof.bio if prof is not None else "",
                    creator_level=prof.creator_level if prof is not None else 1,
                    character_count=len(chars),
                    follower_count=follower_counts.get(cid, 0),
                    total_chats=total_chats,
                    total_tips=total_tips,
                    hot_score_sum=round(hot_sum, 2),
                )
            )
        creator_items.sort(
            key=lambda item: (item.hot_score_sum, item.follower_count, item.total_tips),
            reverse=True,
        )

        return sc.CommunityLeaderboardsData(
            period=period,
            generated_at=now,
            hot_characters=[_to_char_list_item(r, profiles) for r in hot_rows],
            chat_characters=[_to_char_list_item(r, profiles) for r in chat_rows],
            top_creators=creator_items[:limit],
        )

    @staticmethod
    async def get_creator_profile(
        db: AsyncSession,
        creator_id: uuid.UUID,
        *,
        current_user: User | None = None,
    ) -> sc.CreatorPublicProfileData:
        """查询创作者公开主页档案、真实粉丝与统计及名下公开角色卡。"""
        user_row = (
            await db.execute(
                select(User).where(User.id == creator_id, User.status != "deleted")
            )
        ).scalar_one_or_none()
        if user_row is None:
            raise NotFoundException("目标创作者不存在")

        profiles = await load_user_profiles(db, {creator_id})
        prof = profiles.get(creator_id)
        follower_count = await count_creator_followers(db, creator_id)

        is_following = False
        if current_user is not None and current_user.id != creator_id:
            f_stmt = select(CharacterFollow.id).where(
                CharacterFollow.follower_id == current_user.id,
                CharacterFollow.creator_id == creator_id,
            )
            is_following = (await db.execute(f_stmt)).scalar_one_or_none() is not None

        c_stmt = (
            select(Character)
            .outerjoin(CharacterMetrics, CharacterMetrics.character_id == Character.id)
            .options(selectinload(Character.metrics))
            .where(Character.creator_id == creator_id, Character.status == "published")
            .order_by(
                desc(func.coalesce(CharacterMetrics.hot_score, 0.0)),
                desc(Character.created_at),
            )
        )
        chars = list((await db.execute(c_stmt)).scalars().all())

        total_chats = sum(int(c.metrics.chat_count) if c.metrics else 0 for c in chars)
        total_msgs = sum(int(c.metrics.message_count) if c.metrics else 0 for c in chars)
        total_likes = sum(int(c.metrics.like_count) if c.metrics else 0 for c in chars)
        total_tips = sum(int(c.metrics.tip_total_coins) if c.metrics else 0 for c in chars)

        return sc.CreatorPublicProfileData(
            user_id=user_row.id,
            username=prof.username if prof is not None else "未知创作者",
            avatar_url=prof.avatar_url if prof is not None else "",
            bio=prof.bio if prof is not None else "",
            creator_level=prof.creator_level if prof is not None else 1,
            player_level=prof.player_level if prof is not None else 1,
            follower_count=follower_count,
            is_following=is_following,
            character_count=len(chars),
            total_chats=total_chats,
            total_messages=total_msgs,
            total_likes=total_likes,
            total_tips=total_tips,
            joined_at=user_row.created_at,
            characters=[_to_char_list_item(c, profiles) for c in chars],
        )

    @staticmethod
    async def get_tags_directory(db: AsyncSession) -> sc.CommunityTagsDirectoryData:
        """实时聚合全站公开角色卡的题材分类与全部标签专题目录。"""
        stmt = (
            select(Character)
            .outerjoin(CharacterMetrics, CharacterMetrics.character_id == Character.id)
            .options(selectinload(Character.metrics))
            .where(Character.status == "published")
            .order_by(
                desc(func.coalesce(CharacterMetrics.hot_score, 0.0)),
                desc(Character.created_at),
            )
        )
        rows = list((await db.execute(stmt)).scalars().all())

        cat_counts: dict[str, int] = defaultdict(int)
        cat_chats: dict[str, int] = defaultdict(int)
        cat_sample: dict[str, tuple[str, str]] = {}

        tag_counts: dict[str, int] = defaultdict(int)
        tag_sample: dict[str, str] = {}

        for row in rows:
            cat = (row.category or "other").strip() or "other"
            cat_counts[cat] += 1
            cat_chats[cat] += int(row.metrics.chat_count) if row.metrics else 0
            if cat not in cat_sample or (not cat_sample[cat][0] and row.avatar_url):
                cat_sample[cat] = (row.avatar_url or "", row.name)

            for raw_tag in row.tags or []:
                if isinstance(raw_tag, str) and (t := raw_tag.strip()):
                    tag_counts[t] += 1
                    if t not in tag_sample or (not tag_sample[t] and row.avatar_url):
                        tag_sample[t] = row.avatar_url or ""

        categories = [
            sc.CommunityCategoryItem(
                category=cat,
                character_count=cnt,
                total_chats=cat_chats[cat],
                sample_cover_url=cat_sample.get(cat, ("", ""))[0],
                sample_character_name=cat_sample.get(cat, ("", ""))[1],
            )
            for cat, cnt in sorted(cat_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ]
        tags = [
            sc.CommunityTagItem(
                tag=tag,
                character_count=cnt,
                sample_cover_url=tag_sample.get(tag, ""),
            )
            for tag, cnt in sorted(tag_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ]

        return sc.CommunityTagsDirectoryData(
            total_published_characters=len(rows),
            categories=categories,
            tags=tags,
        )

    @staticmethod
    async def list_public_system_presets(db: AsyncSession) -> sc.PublicTavernPresetListData:
        """公开只读查询全站已启用的系统内置酒馆预设供广场浏览与克隆。"""
        stmt = (
            select(TavernPreset)
            .where(TavernPreset.scope == "system", TavernPreset.is_active.is_(True))
            .order_by(TavernPreset.is_default.desc(), TavernPreset.updated_at.desc())
        )
        rows = list((await db.execute(stmt)).scalars().all())
        return sc.PublicTavernPresetListData(
            items=[TavernPresetData.model_validate(r) for r in rows]
        )


__all__ = ["CommunityService"]
