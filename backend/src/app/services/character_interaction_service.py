"""角色互动、关注、评论、打赏与安全序言预览领域服务。

承载点赞/收藏/1-5星评分/创作者关注/楼中楼评论/CSO 90-10 打赏以及公共角色可见性与
指标行锁辅助能力, 确保非 published 角色严格受防 IDOR 边界保护。

Usage:
    from app.services.character_interaction_service import CharacterInteractionService
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import BadRequestException, ForbiddenException, NotFoundException
from app.core.response import PaginatedData
from app.models.character import (
    Character,
    CharacterComment,
    CharacterFollow,
    CharacterInteraction,
    CharacterMetrics,
)
from app.models.user import User, UserProfile, WalletTransaction
from app.schemas import character as sc
from app.schemas.wallet import TransferTipRequest
from app.services.card_codec_service import render_prologue_preview
from app.services.wallet_service import WalletService

_MIN_TIP_IDEM_LEN = 4


def calc_average_rating(rating_sum: int, rating_count: int) -> float:
    """计算保留两位小数的平均星级分 (0.0 至 5.0)。"""
    return 0.0 if rating_count <= 0 else round(min(5.0, max(0.0, rating_sum / rating_count)), 2)


def calc_hot_score(metrics: CharacterMetrics) -> float:
    """综合对话、点赞、收藏、评论、评分、浏览与打赏计算角色热度分。"""
    avg = calc_average_rating(metrics.rating_sum, metrics.rating_count)
    score = (
        metrics.chat_count * 5.0
        + metrics.like_count * 3.0
        + metrics.favorite_count * 4.0
        + metrics.comment_count * 2.0
        + avg * min(metrics.rating_count, 50) * 1.5
        + metrics.view_count * 0.1
        + metrics.tip_total_coins * 0.05
    )
    return round(score, 4)


def build_metrics_dto(metrics: CharacterMetrics | None) -> sc.CharacterMetricsData:
    """将 ORM 指标实体序列化为含平均分的强类型响应载荷。"""
    if metrics is None:
        return sc.CharacterMetricsData()
    return sc.CharacterMetricsData(
        view_count=metrics.view_count, chat_count=metrics.chat_count,
        message_count=metrics.message_count, like_count=metrics.like_count,
        favorite_count=metrics.favorite_count, comment_count=metrics.comment_count,
        rating_count=metrics.rating_count, rating_sum=metrics.rating_sum,
        average_rating=calc_average_rating(metrics.rating_sum, metrics.rating_count),
        tip_total_coins=metrics.tip_total_coins, hot_score=metrics.hot_score,
    )


async def load_user_profiles(
    db: AsyncSession, user_ids: set[uuid.UUID]
) -> dict[uuid.UUID, UserProfile]:
    """批量加载用户资料映射, 消除列表与评论查询的 N+1 问题。"""
    if not user_ids:
        return {}
    stmt = select(UserProfile).where(UserProfile.user_id.in_(list(user_ids)))
    return {row.user_id: row for row in (await db.execute(stmt)).scalars().all()}


def new_character_metrics(
    character_id: uuid.UUID, now: datetime | None = None
) -> CharacterMetrics:
    """构造全零初始化的角色聚合指标行, 避免刷新前字段为空值。"""
    ts = now or datetime.now(UTC)
    return CharacterMetrics(
        character_id=character_id, view_count=0, chat_count=0, message_count=0,
        like_count=0, favorite_count=0, comment_count=0, rating_count=0, rating_sum=0,
        tip_total_coins=0, hot_score=0.0, created_at=ts, updated_at=ts,
    )


async def lock_character_metrics(db: AsyncSession, character_id: uuid.UUID) -> CharacterMetrics:
    """悲观行锁加载或兜底初始化角色聚合指标行。"""
    stmt = (
        select(CharacterMetrics)
        .where(CharacterMetrics.character_id == character_id)
        .with_for_update()
    )
    if (metrics := (await db.execute(stmt)).scalar_one_or_none()) is None:
        metrics = new_character_metrics(character_id)
        db.add(metrics)
        await db.flush()
    return metrics


async def load_active_character(
    db: AsyncSession, character_id: uuid.UUID, *, with_metrics: bool = True
) -> Character:
    """按主键加载未删除角色卡, 不存在则抛出 404。"""
    stmt = select(Character).where(Character.id == character_id, Character.status != "deleted")
    if with_metrics:
        stmt = stmt.options(selectinload(Character.metrics))
    if (char := (await db.execute(stmt)).scalar_one_or_none()) is None:
        raise NotFoundException("角色卡不存在")
    return char


async def load_viewable_character(
    db: AsyncSession, character_id: uuid.UUID, current_user: User | None
) -> Character:
    """防 IDOR 加载: 非 published 角色仅创作者本人可见, 其余统一抛出 404。"""
    char = await load_active_character(db, character_id)
    if char.status != "published" and (current_user is None or char.creator_id != current_user.id):
        raise NotFoundException("角色卡不存在")
    return char


async def load_published_character(db: AsyncSession, character_id: uuid.UUID) -> Character:
    """加载公开已发布角色卡, 非发布态统一拒绝互动并抛出 404。"""
    stmt = select(Character).where(Character.id == character_id, Character.status == "published")
    if (char := (await db.execute(stmt)).scalar_one_or_none()) is None:
        raise NotFoundException("角色卡不存在或尚未公开发布")
    return char


async def count_creator_followers(db: AsyncSession, creator_id: uuid.UUID) -> int:
    """从 character_follows 表统计创作者真实粉丝总数。"""
    stmt = select(func.count(CharacterFollow.id)).where(CharacterFollow.creator_id == creator_id)
    return int((await db.execute(stmt)).scalar_one() or 0)


def _comment_dto(
    comment: CharacterComment,
    profiles: dict[uuid.UUID, UserProfile],
    tipped_map: dict[uuid.UUID, int] | None = None,
) -> sc.CharacterCommentData:
    """装配单条角色评论视图模型, 附带评论者等级与对该角色的累计打赏额。"""
    prof = profiles.get(comment.user_id)
    return sc.CharacterCommentData(
        id=comment.id, character_id=comment.character_id, user_id=comment.user_id,
        username=prof.username if prof is not None else "匿名旅人",
        avatar_url=prof.avatar_url if prof is not None else "",
        player_level=prof.player_level if prof is not None else 1,
        creator_level=prof.creator_level if prof is not None else 1,
        tipped_total=(tipped_map or {}).get(comment.user_id, 0),
        parent_id=comment.parent_id, content=comment.content,
        created_at=comment.created_at, updated_at=comment.updated_at,
    )


async def _lock_interaction(
    db: AsyncSession, user_id: uuid.UUID, character_id: uuid.UUID
) -> CharacterInteraction:
    """悲观行锁获取或初始化用户与角色的唯一互动记录。"""
    stmt = select(CharacterInteraction).where(
        CharacterInteraction.user_id == user_id,
        CharacterInteraction.character_id == character_id,
    ).with_for_update()
    if (inter := (await db.execute(stmt)).scalar_one_or_none()) is None:
        now = datetime.now(UTC)
        inter = CharacterInteraction(
            id=uuid.uuid4(), user_id=user_id, character_id=character_id,
            is_liked=False, is_favorited=False, rating=None, created_at=now, updated_at=now,
        )
        db.add(inter)
        await db.flush()
    return inter


async def _toggle_flag(
    db: AsyncSession,
    character_id: uuid.UUID,
    user_id: uuid.UUID,
    flag_attr: Literal["is_liked", "is_favorited"],
    count_attr: Literal["like_count", "favorite_count"],
) -> tuple[bool, int, float]:
    """切换公开角色点赞或收藏布尔态并原子同步计数与热度分。"""
    await load_published_character(db, character_id)
    metrics = await lock_character_metrics(db, character_id)
    inter = await _lock_interaction(db, user_id, character_id)
    new_flag = not bool(getattr(inter, flag_attr))
    setattr(inter, flag_attr, new_flag)
    new_count = max(0, int(getattr(metrics, count_attr)) + (1 if new_flag else -1))
    setattr(metrics, count_attr, new_count)
    metrics.hot_score = calc_hot_score(metrics)
    await db.flush()
    await db.commit()
    return new_flag, new_count, metrics.hot_score


class CharacterInteractionService:
    """角色社交点赞、收藏、评分、关注、评论、打赏与安全序言预览领域服务。"""

    @staticmethod
    def preview_prologue(request: sc.ProloguePreviewRequest) -> sc.ProloguePreviewData:
        """从结构化角色人设生成经严格 HTML 转义的安全序言展示片段。"""
        return render_prologue_preview(request)

    @staticmethod
    async def toggle_like(
        db: AsyncSession, character_id: uuid.UUID, current_user: User
    ) -> sc.ToggleLikeData:
        """切换公开角色点赞状态并原子同步 like_count 与 hot_score。"""
        liked, count, score = await _toggle_flag(
            db, character_id, current_user.id, "is_liked", "like_count"
        )
        return sc.ToggleLikeData(
            character_id=character_id, is_liked=liked, like_count=count, hot_score=score
        )

    @staticmethod
    async def toggle_favorite(
        db: AsyncSession, character_id: uuid.UUID, current_user: User
    ) -> sc.ToggleFavoriteData:
        """切换公开角色收藏状态并原子同步 favorite_count 与 hot_score。"""
        fav, count, score = await _toggle_flag(
            db, character_id, current_user.id, "is_favorited", "favorite_count"
        )
        return sc.ToggleFavoriteData(
            character_id=character_id, is_favorited=fav, favorite_count=count, hot_score=score
        )

    @staticmethod
    async def rate_character(
        db: AsyncSession, character_id: uuid.UUID, current_user: User, rating: int
    ) -> sc.RateCharacterData:
        """对公开角色进行 1-5 星评分 (支持覆盖改分并精确维护 rating_count/rating_sum)。"""
        await load_published_character(db, character_id)
        metrics = await lock_character_metrics(db, character_id)
        inter = await _lock_interaction(db, current_user.id, character_id)
        if inter.rating is None:
            metrics.rating_count += 1
            metrics.rating_sum += rating
        else:
            metrics.rating_sum = max(0, metrics.rating_sum - inter.rating + rating)
        inter.rating = rating
        metrics.hot_score = calc_hot_score(metrics)
        await db.flush()
        await db.commit()
        return sc.RateCharacterData(
            character_id=character_id, rating=rating, rating_count=metrics.rating_count,
            rating_sum=metrics.rating_sum,
            average_rating=calc_average_rating(metrics.rating_sum, metrics.rating_count),
            hot_score=metrics.hot_score,
        )

    @staticmethod
    async def toggle_follow_creator(
        db: AsyncSession, creator_id: uuid.UUID, current_user: User
    ) -> sc.ToggleFollowData:
        """切换关注创作者状态 (严禁自关注) 并返回真实粉丝计数。"""
        if creator_id == current_user.id:
            raise BadRequestException("不能关注自己")
        u_stmt = select(User.id).where(User.id == creator_id, User.status != "deleted")
        if (await db.execute(u_stmt)).scalar_one_or_none() is None:
            raise NotFoundException("目标创作者不存在")

        f_stmt = select(CharacterFollow).where(
            CharacterFollow.follower_id == current_user.id,
            CharacterFollow.creator_id == creator_id,
        )
        if (existing := (await db.execute(f_stmt)).scalar_one_or_none()) is not None:
            await db.delete(existing)
            is_following = False
        else:
            db.add(
                CharacterFollow(
                    id=uuid.uuid4(), follower_id=current_user.id, creator_id=creator_id,
                    created_at=datetime.now(UTC),
                )
            )
            is_following = True
        await db.flush()
        follower_count = await count_creator_followers(db, creator_id)
        await db.commit()
        return sc.ToggleFollowData(
            creator_id=creator_id, is_following=is_following, follower_count=follower_count
        )

    @staticmethod
    async def list_comments(
        db: AsyncSession, character_id: uuid.UUID, *,
        current_user: User | None = None, sort: sc.CharacterCommentSort = "latest",
        page: int = 1, page_size: int = 20,
    ) -> PaginatedData[sc.CharacterCommentData]:
        """分页查询角色卡有效评论列表 (支持最新/最早排序并附带评论者等级与打赏额)。"""
        await load_viewable_character(db, character_id, current_user)
        conds = (
            CharacterComment.character_id == character_id,
            CharacterComment.is_deleted.is_(False),
        )
        total = int(
            (await db.execute(select(func.count(CharacterComment.id)).where(*conds))).scalar_one()
            or 0
        )
        order_cols = (
            (CharacterComment.created_at.asc(), CharacterComment.id.asc())
            if sort == "oldest"
            else (CharacterComment.created_at.desc(), CharacterComment.id.desc())
        )
        stmt = (
            select(CharacterComment).where(*conds).order_by(*order_cols)
            .offset((page - 1) * page_size).limit(page_size)
        )
        rows = list((await db.execute(stmt)).scalars().all())
        user_ids = {r.user_id for r in rows}
        profiles = await load_user_profiles(db, user_ids)
        tipped_map: dict[uuid.UUID, int] = {}
        if user_ids:
            tip_stmt = (
                select(WalletTransaction.user_id, func.sum(func.abs(WalletTransaction.amount)))
                .where(
                    WalletTransaction.tx_type == "tip_send",
                    WalletTransaction.reference_type == "character",
                    WalletTransaction.reference_id == str(character_id),
                    WalletTransaction.user_id.in_(user_ids),
                )
                .group_by(WalletTransaction.user_id)
            )
            tipped_map = {
                uid: int(total_amt or 0) for uid, total_amt in (await db.execute(tip_stmt)).all()
            }
        return PaginatedData[sc.CharacterCommentData](
            items=[_comment_dto(r, profiles, tipped_map) for r in rows], total=total, page=page,
            page_size=page_size, has_more=(page * page_size) < total,
        )

    @staticmethod
    async def list_tip_leaderboard(
        db: AsyncSession, character_id: uuid.UUID, *,
        current_user: User | None = None, limit: int = 10,
    ) -> sc.CharacterTipLeaderboardData:
        """从不可变资金流水账本实时聚合角色卡打赏排行榜。"""
        await load_viewable_character(db, character_id, current_user)
        base_conds = (
            WalletTransaction.tx_type == "tip_send",
            WalletTransaction.reference_type == "character",
            WalletTransaction.reference_id == str(character_id),
        )
        agg_stmt = select(
            func.coalesce(func.sum(func.abs(WalletTransaction.amount)), 0),
            func.count(WalletTransaction.id),
            func.count(func.distinct(WalletTransaction.user_id)),
        ).where(*base_conds)
        total_coins, total_tips, unique_supporters = (await db.execute(agg_stmt)).one()

        top_stmt = (
            select(
                WalletTransaction.user_id,
                func.sum(func.abs(WalletTransaction.amount)).label("amt"),
                func.count(WalletTransaction.id).label("cnt"),
                func.max(WalletTransaction.created_at).label("last_at"),
            )
            .where(*base_conds)
            .group_by(WalletTransaction.user_id)
            .order_by(func.sum(func.abs(WalletTransaction.amount)).desc())
            .limit(limit)
        )
        top_rows = (await db.execute(top_stmt)).all()
        profiles = await load_user_profiles(db, {r[0] for r in top_rows})
        items: list[sc.CharacterTipLeaderItem] = []
        for uid, amt, cnt, last_at in top_rows:
            prof = profiles.get(uid)
            items.append(
                sc.CharacterTipLeaderItem(
                    user_id=uid,
                    username=prof.username if prof is not None else "匿名旅人",
                    avatar_url=prof.avatar_url if prof is not None else "",
                    player_level=prof.player_level if prof is not None else 1,
                    total_amount=int(amt or 0),
                    tip_count=int(cnt or 0),
                    last_tipped_at=last_at or datetime.now(UTC),
                )
            )
        return sc.CharacterTipLeaderboardData(
            character_id=character_id,
            total_coins=int(total_coins or 0),
            total_tip_count=int(total_tips or 0),
            unique_supporters=int(unique_supporters or 0),
            items=items,
        )

    @staticmethod
    async def create_comment(
        db: AsyncSession, character_id: uuid.UUID, current_user: User,
        request: sc.CharacterCommentCreateRequest,
    ) -> sc.CharacterCommentData:
        """在公开角色下发表评论或楼中楼回复, 原子递增 comment_count。"""
        await load_published_character(db, character_id)
        if request.parent_id is not None:
            p_stmt = select(CharacterComment.id).where(
                CharacterComment.id == request.parent_id,
                CharacterComment.character_id == character_id,
                CharacterComment.is_deleted.is_(False),
            )
            if (await db.execute(p_stmt)).scalar_one_or_none() is None:
                raise NotFoundException("回复的目标评论不存在")

        metrics = await lock_character_metrics(db, character_id)
        now = datetime.now(UTC)
        comment = CharacterComment(
            id=uuid.uuid4(), character_id=character_id, user_id=current_user.id,
            parent_id=request.parent_id, content=request.content, is_deleted=False,
            created_at=now, updated_at=now,
        )
        db.add(comment)
        metrics.comment_count += 1
        metrics.hot_score = calc_hot_score(metrics)
        await db.flush()
        await db.commit()
        return _comment_dto(comment, await load_user_profiles(db, {current_user.id}))

    @staticmethod
    async def delete_comment(
        db: AsyncSession, character_id: uuid.UUID, comment_id: uuid.UUID, current_user: User
    ) -> sc.CharacterCommentDeleteData:
        """软删除评论 (仅评论作者或角色创作者可执行), 同步递减 comment_count。"""
        char = await load_active_character(db, character_id, with_metrics=False)
        cm_stmt = select(CharacterComment).where(
            CharacterComment.id == comment_id, CharacterComment.character_id == character_id,
            CharacterComment.is_deleted.is_(False),
        )
        if (comment := (await db.execute(cm_stmt)).scalar_one_or_none()) is None:
            raise NotFoundException("评论不存在")
        if comment.user_id != current_user.id and char.creator_id != current_user.id:
            raise ForbiddenException("仅评论作者或角色创作者可删除该评论")

        comment.is_deleted = True
        comment.updated_at = datetime.now(UTC)
        metrics = await lock_character_metrics(db, character_id)
        metrics.comment_count = max(0, metrics.comment_count - 1)
        metrics.hot_score = calc_hot_score(metrics)
        await db.flush()
        await db.commit()
        return sc.CharacterCommentDeleteData(
            comment_id=comment.id, deleted=True, comment_count=metrics.comment_count
        )

    @staticmethod
    async def tip_character(
        db: AsyncSession, character_id: uuid.UUID, current_user: User,
        request: sc.CharacterTipRequest, idempotency_key: str,
    ) -> sc.CharacterTipData:
        """复用 CSO WalletService.transfer_tip 完成 90/10 分成打赏并累加获赏指标。"""
        cleaned_key = idempotency_key.strip()
        if len(cleaned_key) < _MIN_TIP_IDEM_LEN:
            raise BadRequestException("打赏请求必须携带有效的 Idempotency-Key")

        char = await load_published_character(db, character_id)
        if char.creator_id == current_user.id:
            raise BadRequestException("不能给自己创作的角色打赏")

        ex_stmt = select(WalletTransaction.id).where(
            WalletTransaction.idempotency_key == cleaned_key
        )
        is_replay = (await db.execute(ex_stmt)).scalar_one_or_none() is not None
        tip_result = await WalletService.transfer_tip(
            db, sender_id=current_user.id,
            request=TransferTipRequest(
                recipient_user_id=char.creator_id, currency=request.currency,
                amount=request.amount, reference_type="character",
                reference_id=str(char.id), note=request.note,
            ),
            idempotency_key=cleaned_key, commit=False,
        )
        metrics = await lock_character_metrics(db, char.id)
        if not is_replay:
            metrics.tip_total_coins += tip_result.gross_amount
            metrics.hot_score = calc_hot_score(metrics)
            await db.flush()
        await db.commit()
        return sc.CharacterTipData(
            character_id=char.id, tip=tip_result, tip_total_coins=metrics.tip_total_coins
        )


__all__ = [
    "CharacterInteractionService",
    "build_metrics_dto",
    "calc_average_rating",
    "calc_hot_score",
    "count_creator_followers",
    "load_active_character",
    "load_published_character",
    "load_user_profiles",
    "load_viewable_character",
    "lock_character_metrics",
    "new_character_metrics",
]
