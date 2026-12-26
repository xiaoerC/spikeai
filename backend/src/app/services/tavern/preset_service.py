"""酒馆预设全量 DB 持久化与 Redis 版本缓存服务。

全部系统预设与用户自定义预设统一落库 ``tavern_presets``, 禁止读写本地临时文件;
读路径使用版本化 Redis 键 ``tavern:preset:{preset_id}:v{version}`` 加速, Redis 异常时
平滑回退至数据库读取。

Usage:
    from app.services.tavern.preset_service import TavernPresetService

    presets = await TavernPresetService.list_presets(db, user.id)
"""

from __future__ import annotations

import logging
import uuid
from typing import Final

from pydantic import ValidationError
from redis.exceptions import RedisError
from sqlalchemy import case, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenException, NotFoundException
from app.core.redis import get_redis_client
from app.models.tavern import TavernPreset
from app.schemas.tavern import (
    TavernPresetCreateRequest,
    TavernPresetData,
    TavernPresetDeleteData,
    TavernPresetListData,
    TavernPresetUpdateRequest,
)

logger = logging.getLogger(__name__)

_CACHE_TTL_SECONDS: Final[int] = 1800


def build_preset_cache_key(preset_id: uuid.UUID, version: int) -> str:
    """构造酒馆预设版本化 Redis 缓存键 ``tavern:preset:{preset_id}:v{version}``。"""
    return f"tavern:preset:{preset_id}:v{version}"


def _build_latest_version_key(preset_id: uuid.UUID) -> str:
    """构造指向预设最新版本号的 Redis 辅助索引键。"""
    return f"tavern:preset:{preset_id}:latest_v"


async def _read_preset_cache(preset_id: uuid.UUID) -> TavernPresetData | None:
    """尝试从 Redis 读取预设最新版本的序列化缓存, 故障或未命中时返回 ``None``。"""
    try:
        client = get_redis_client()
        raw_version = await client.get(_build_latest_version_key(preset_id))
        if not raw_version:
            return None
        version = int(raw_version)
        if version < 1:
            return None
        raw_payload = await client.get(build_preset_cache_key(preset_id, version))
        if not raw_payload:
            return None
        return TavernPresetData.model_validate_json(raw_payload)
    except (RedisError, OSError, TimeoutError, ValueError, ValidationError) as exc:
        logger.warning(
            "Redis 读取酒馆预设缓存失败, 回退数据库查询: preset_id=%s err=%s",
            preset_id,
            exc,
        )
        return None


async def _write_preset_cache(data: TavernPresetData) -> None:
    """将酒馆预设按当前版本号写入 Redis 缓存, 故障时仅记录告警不中断主流程。"""
    try:
        client = get_redis_client()
        payload = data.model_dump_json()
        async with client.pipeline(transaction=False) as pipe:
            pipe.set(
                build_preset_cache_key(data.id, data.version),
                payload,
                ex=_CACHE_TTL_SECONDS,
            )
            pipe.set(
                _build_latest_version_key(data.id),
                str(data.version),
                ex=_CACHE_TTL_SECONDS,
            )
            await pipe.execute()
    except (RedisError, OSError, TimeoutError) as exc:
        logger.warning(
            "Redis 写入酒馆预设缓存失败, 跳过缓存: preset_id=%s v=%d err=%s",
            data.id,
            data.version,
            exc,
        )


async def _evict_preset_cache(preset_id: uuid.UUID, version: int) -> None:
    """清理指定版本与最新版本指针的 Redis 缓存键。"""
    try:
        client = get_redis_client()
        await client.delete(
            build_preset_cache_key(preset_id, version),
            _build_latest_version_key(preset_id),
        )
    except (RedisError, OSError, TimeoutError) as exc:
        logger.warning(
            "Redis 清理酒馆预设缓存失败: preset_id=%s v=%d err=%s",
            preset_id,
            version,
            exc,
        )


def _assert_preset_readable(preset: TavernPresetData, user_id: uuid.UUID) -> None:
    """校验用户是否有权读取目标预设 (系统启用预设或本人私有预设)。"""
    if preset.scope == "system":
        if not preset.is_active:
            raise NotFoundException("酒馆预设不存在", details={"preset_id": str(preset.id)})
        return
    if preset.owner_user_id != user_id:
        raise ForbiddenException("无权访问他人的酒馆预设")


def _assert_user_preset_writable(preset: TavernPreset, user_id: uuid.UUID) -> None:
    """校验用户写权限: 严禁修改/删除 ``system`` 预设或他人 ``user`` 预设。"""
    if preset.scope == "system":
        raise ForbiddenException("系统内置酒馆预设禁止修改或删除")
    if preset.owner_user_id != user_id:
        raise ForbiddenException("无权修改或删除他人的酒馆预设")


class TavernPresetService:
    """酒馆预设全量 DB 持久化与版本缓存业务服务。"""

    @staticmethod
    async def list_presets(db: AsyncSession, user_id: uuid.UUID) -> TavernPresetListData:
        """返回所有已启用的系统预设以及当前用户本人创建的自定义预设。"""
        scope_order = case((TavernPreset.scope == "system", 0), else_=1)
        stmt = (
            select(TavernPreset)
            .where(
                or_(
                    (TavernPreset.scope == "system") & TavernPreset.is_active.is_(True),
                    (TavernPreset.scope == "user") & (TavernPreset.owner_user_id == user_id),
                )
            )
            .order_by(
                scope_order.asc(),
                TavernPreset.is_default.desc(),
                TavernPreset.updated_at.desc(),
            )
        )
        rows = list((await db.execute(stmt)).scalars().all())
        items = [TavernPresetData.model_validate(row) for row in rows]
        return TavernPresetListData(items=items, total=len(items))

    @staticmethod
    async def get_preset(
        db: AsyncSession,
        preset_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> TavernPresetData:
        """按 ID 读取单个酒馆预设 (Redis 版本缓存优先, 失败回退数据库)。"""
        cached = await _read_preset_cache(preset_id)
        if cached is not None:
            _assert_preset_readable(cached, user_id)
            return cached

        preset = await db.get(TavernPreset, preset_id)
        if preset is None:
            raise NotFoundException("酒馆预设不存在", details={"preset_id": str(preset_id)})

        data = TavernPresetData.model_validate(preset)
        _assert_preset_readable(data, user_id)
        await _write_preset_cache(data)
        return data

    @staticmethod
    async def create_user_preset(
        db: AsyncSession,
        user_id: uuid.UUID,
        request: TavernPresetCreateRequest,
    ) -> TavernPresetData:
        """创建归属当前用户的 ``scope='user'`` 预设并写入版本 1 缓存。"""
        if request.is_default:
            await db.execute(
                update(TavernPreset)
                .where(
                    TavernPreset.scope == "user",
                    TavernPreset.owner_user_id == user_id,
                    TavernPreset.is_default.is_(True),
                )
                .values(is_default=False)
            )

        preset = TavernPreset(
            scope="user",
            owner_user_id=user_id,
            name=request.name,
            description=request.description,
            is_default=request.is_default,
            is_active=True,
            prompts_json=[item.model_dump(mode="json") for item in request.prompts_json],
            prompt_order_json=[item.model_dump(mode="json") for item in request.prompt_order_json],
            sampling_params_json=request.sampling_params_json.model_dump(
                mode="json",
                exclude_none=True,
            ),
            regex_scripts_json=[
                item.model_dump(mode="json") for item in request.regex_scripts_json
            ],
            formatting_json=request.formatting_json.model_dump(mode="json"),
            version=1,
        )
        db.add(preset)
        await db.commit()
        await db.refresh(preset)

        data = TavernPresetData.model_validate(preset)
        await _write_preset_cache(data)
        return data

    @staticmethod
    async def update_user_preset(
        db: AsyncSession,
        preset_id: uuid.UUID,
        user_id: uuid.UUID,
        request: TavernPresetUpdateRequest,
    ) -> TavernPresetData:
        """更新本人自定义预设, 严格拒绝改动系统预设并单调递增 ``version``。"""
        stmt = select(TavernPreset).where(TavernPreset.id == preset_id).with_for_update()
        preset = (await db.execute(stmt)).scalar_one_or_none()
        if preset is None:
            raise NotFoundException("酒馆预设不存在", details={"preset_id": str(preset_id)})

        _assert_user_preset_writable(preset, user_id)
        old_version = preset.version

        if request.is_default is True:
            await db.execute(
                update(TavernPreset)
                .where(
                    TavernPreset.scope == "user",
                    TavernPreset.owner_user_id == user_id,
                    TavernPreset.id != preset.id,
                    TavernPreset.is_default.is_(True),
                )
                .values(is_default=False)
            )

        if request.name is not None:
            preset.name = request.name
        if request.description is not None:
            preset.description = request.description
        if request.is_default is not None:
            preset.is_default = request.is_default
        if request.is_active is not None:
            preset.is_active = request.is_active
        if request.prompts_json is not None:
            preset.prompts_json = [item.model_dump(mode="json") for item in request.prompts_json]
        if request.prompt_order_json is not None:
            preset.prompt_order_json = [
                item.model_dump(mode="json") for item in request.prompt_order_json
            ]
        if request.sampling_params_json is not None:
            preset.sampling_params_json = request.sampling_params_json.model_dump(
                mode="json",
                exclude_none=True,
            )
        if request.regex_scripts_json is not None:
            preset.regex_scripts_json = [
                item.model_dump(mode="json") for item in request.regex_scripts_json
            ]
        if request.formatting_json is not None:
            preset.formatting_json = request.formatting_json.model_dump(mode="json")

        preset.version = old_version + 1
        await db.commit()
        await db.refresh(preset)

        data = TavernPresetData.model_validate(preset)
        await _evict_preset_cache(preset.id, old_version)
        await _write_preset_cache(data)
        return data

    @staticmethod
    async def delete_user_preset(
        db: AsyncSession,
        preset_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> TavernPresetDeleteData:
        """删除本人自定义预设并失效对应 Redis 版本缓存。"""
        stmt = select(TavernPreset).where(TavernPreset.id == preset_id).with_for_update()
        preset = (await db.execute(stmt)).scalar_one_or_none()
        if preset is None:
            raise NotFoundException("酒馆预设不存在", details={"preset_id": str(preset_id)})

        _assert_user_preset_writable(preset, user_id)
        old_version = preset.version

        await db.delete(preset)
        await db.commit()
        await _evict_preset_cache(preset_id, old_version)
        return TavernPresetDeleteData(deleted_id=preset_id, deleted=True)


__all__ = ["TavernPresetService", "build_preset_cache_key"]
