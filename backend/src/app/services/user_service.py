"""C 端用户资料读写与邀请统计领域服务。

Usage:
    from app.services.user_service import UserService, build_user_profile_data

    profile = await UserService.get_profile(db, user.id)
"""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import NotFoundException
from app.models.user import User, UserProfile, WalletTransaction
from app.schemas.user import InviteSummaryData, UpdateProfileRequest, UserProfileData
from app.services.wallet_service import INVITE_REWARD_STAR_COINS


def build_user_profile_data(user: User) -> UserProfileData:
    """将已加载 profile 与 wallet 关联的 User ORM 实体装配为强类型资料快照。"""
    profile = user.profile
    wallet = user.wallet
    if profile is None or wallet is None:
        raise NotFoundException("用户资料或钱包未初始化", details={"user_id": str(user.id)})

    return UserProfileData(
        user_id=user.id,
        email=user.email,
        username=profile.username,
        is_custom_username=profile.is_custom_username,
        avatar_url=profile.avatar_url,
        bio=profile.bio,
        invite_code=user.invite_code,
        vip_level=profile.vip_level,
        player_level=profile.player_level,
        player_xp=profile.player_xp,
        creator_level=profile.creator_level,
        creator_xp=profile.creator_xp,
        badges=list(profile.badges or []),
        star_coins=wallet.star_coins,
        moon_gems=wallet.moon_gems,
        created_at=user.created_at,
    )


class UserService:
    """C 端用户资料与邀请统计业务服务。"""

    @staticmethod
    async def get_profile(db: AsyncSession, user_id: uuid.UUID) -> UserProfileData:
        """按用户 ID 预加载资料与钱包并返回完整用户快照。"""
        stmt = (
            select(User)
            .options(selectinload(User.profile), selectinload(User.wallet))
            .where(User.id == user_id, User.status != "deleted")
        )
        user = (await db.execute(stmt)).scalar_one_or_none()
        if user is None:
            raise NotFoundException("用户不存在", details={"user_id": str(user_id)})
        return build_user_profile_data(user)

    @staticmethod
    async def update_profile(
        db: AsyncSession,
        user_id: uuid.UUID,
        request: UpdateProfileRequest,
        *,
        commit: bool = True,
    ) -> UserProfileData:
        """锁定并更新用户展示资料 (昵称、头像、简介), 同步标记自定义昵称状态。"""
        profile_stmt = (
            select(UserProfile).where(UserProfile.user_id == user_id).with_for_update()
        )
        profile = (await db.execute(profile_stmt)).scalar_one_or_none()
        if profile is None:
            raise NotFoundException("用户资料不存在", details={"user_id": str(user_id)})

        if request.username is not None:
            profile.username = request.username
            profile.is_custom_username = True
        if request.avatar_url is not None:
            profile.avatar_url = request.avatar_url
        if request.bio is not None:
            profile.bio = request.bio

        await db.flush()
        if commit:
            await db.commit()

        return await UserService.get_profile(db, user_id)

    @staticmethod
    async def get_invite_summary(db: AsyncSession, user: User) -> InviteSummaryData:
        """汇总当前用户的专属邀请码、有效邀请人数及累计邀请星元奖励。"""
        count_stmt = select(func.count(User.id)).where(User.invited_by_id == user.id)
        invited_count = int((await db.execute(count_stmt)).scalar_one() or 0)

        reward_stmt = select(func.coalesce(func.sum(WalletTransaction.amount), 0)).where(
            WalletTransaction.user_id == user.id,
            WalletTransaction.tx_type == "invite_reward",
            WalletTransaction.currency == "star",
        )
        total_reward = int((await db.execute(reward_stmt)).scalar_one() or 0)

        invited_by_code: str | None = None
        if user.invited_by_id is not None:
            inviter_stmt = select(User.invite_code).where(User.id == user.invited_by_id)
            invited_by_code = (await db.execute(inviter_stmt)).scalar_one_or_none()

        return InviteSummaryData(
            invite_code=user.invite_code,
            invited_count=invited_count,
            total_reward_star_coins=total_reward,
            reward_per_invite=INVITE_REWARD_STAR_COINS,
            invited_by_code=invited_by_code,
        )


__all__ = ["UserService", "build_user_profile_data"]
