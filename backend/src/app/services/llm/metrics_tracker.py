"""LLM 模型运行时实时指标滑动窗口追踪器 (Redis 优先, 降级至进程内滑动窗口)。

统计每个模型近期请求的 TTFT (首字延迟中位数)、成功率、截断率与综合负载水位,
用于 C 端公开模型目录透明展示与运行态可观测性。

Usage:
    from app.services.llm.metrics_tracker import get_model_metrics, record_model_metrics

    await record_model_metrics(model_id, ttft_ms=320, total_ms=1800, success=True, truncated=False)
    snapshot = await get_model_metrics(model_id)
"""

from __future__ import annotations

import json
import logging
import statistics
import time
import uuid
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, cast

from redis.exceptions import RedisError

from app.core.redis import get_redis_client
from app.schemas.llm import LoadLevel, ModelMetricsSnapshot

logger = logging.getLogger(__name__)

_METRICS_KEY_PREFIX: Final[str] = "llm:metrics:"
_DEFAULT_WINDOW_SIZE: Final[int] = 100
_DEFAULT_TTL_SECONDS: Final[int] = 3600
_MAX_MEMORY_MODELS: Final[int] = 512


@dataclass(frozen=True)
class MetricSample:
    """单次 LLM 流式调用的可观测指标样本。"""

    ttft_ms: int | None
    total_ms: int
    success: bool
    truncated: bool
    recorded_at: float


def _compute_load_level(
    *,
    sample_count: int,
    ttft_ms: int | None,
    success_rate: float,
    truncation_rate: float,
) -> LoadLevel:
    """依据样本数、首字延迟、成功率与截断率推导归一化负载水位。"""
    if sample_count == 0:
        return "unknown"
    if (
        success_rate < 0.85
        or (ttft_ms is not None and ttft_ms >= 3500)
        or truncation_rate >= 0.35
    ):
        return "high"
    if (
        success_rate < 0.95
        or (ttft_ms is not None and ttft_ms >= 1500)
        or truncation_rate >= 0.15
    ):
        return "medium"
    return "low"


def _aggregate_samples(samples: Sequence[MetricSample]) -> ModelMetricsSnapshot:
    """将滑动窗口内样本聚合为 ``ModelMetricsSnapshot``。"""
    sample_count = len(samples)
    if sample_count == 0:
        return ModelMetricsSnapshot(
            ttft_ms=None,
            success_rate=1.0,
            truncation_rate=0.0,
            load_level="unknown",
            sample_count=0,
        )

    success_samples = [item for item in samples if item.success]
    success_count = len(success_samples)
    success_rate = round(success_count / sample_count, 4)

    if success_count > 0:
        truncated_count = sum(1 for item in success_samples if item.truncated)
        truncation_rate = round(truncated_count / success_count, 4)
    else:
        truncation_rate = 0.0

    ttft_values = [item.ttft_ms for item in samples if item.ttft_ms is not None]
    ttft_ms = round(statistics.median(ttft_values)) if ttft_values else None

    load_level = _compute_load_level(
        sample_count=sample_count,
        ttft_ms=ttft_ms,
        success_rate=success_rate,
        truncation_rate=truncation_rate,
    )
    return ModelMetricsSnapshot(
        ttft_ms=ttft_ms,
        success_rate=success_rate,
        truncation_rate=truncation_rate,
        load_level=load_level,
        sample_count=sample_count,
    )


def _serialize_sample(sample: MetricSample) -> str:
    """将指标样本序列化为紧凑 JSON 字符串。"""
    return json.dumps(
        {
            "ttft_ms": sample.ttft_ms,
            "total_ms": sample.total_ms,
            "success": sample.success,
            "truncated": sample.truncated,
            "ts": round(sample.recorded_at, 3),
        },
        separators=(",", ":"),
    )


def _deserialize_sample(raw: str) -> MetricSample | None:
    """反序列化单条 Redis 指标 JSON, 异常格式安全忽略。"""
    try:
        obj = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if not isinstance(obj, dict):
        return None

    raw_ttft = obj.get("ttft_ms")
    ttft_ms = int(raw_ttft) if isinstance(raw_ttft, (int, float)) and raw_ttft >= 0 else None
    raw_total = obj.get("total_ms", 0)
    total_ms = int(raw_total) if isinstance(raw_total, (int, float)) and raw_total >= 0 else 0
    raw_ts = obj.get("ts", 0.0)
    recorded_at = float(raw_ts) if isinstance(raw_ts, (int, float)) else 0.0
    return MetricSample(
        ttft_ms=ttft_ms,
        total_ms=total_ms,
        success=bool(obj.get("success", False)),
        truncated=bool(obj.get("truncated", False)),
        recorded_at=recorded_at,
    )


class ModelMetricsTracker:
    """支持 Redis 滑动窗口与进程内降级缓冲的 LLM 模型指标追踪器。"""

    def __init__(
        self,
        *,
        window_size: int = _DEFAULT_WINDOW_SIZE,
        ttl_seconds: int = _DEFAULT_TTL_SECONDS,
        max_memory_models: int = _MAX_MEMORY_MODELS,
    ) -> None:
        self._window_size = max(1, window_size)
        self._ttl_seconds = max(60, ttl_seconds)
        self._max_memory_models = max(16, max_memory_models)
        self._memory_windows: dict[str, deque[MetricSample]] = {}

    def clear_memory(self) -> None:
        """清空进程内降级滑动窗口 (用于单元测试隔离)。"""
        self._memory_windows.clear()

    def _record_in_memory(self, model_key: str, sample: MetricSample) -> None:
        """写入进程内定长滑动窗口并限制最大追踪模型数量。"""
        window = self._memory_windows.get(model_key)
        if window is None:
            if len(self._memory_windows) >= self._max_memory_models:
                oldest_key = next(iter(self._memory_windows))
                self._memory_windows.pop(oldest_key, None)
            window = deque(maxlen=self._window_size)
            self._memory_windows[model_key] = window
        window.appendleft(sample)

    async def record_sample(
        self,
        model_id: uuid.UUID | str,
        *,
        ttft_ms: int | None,
        total_ms: int,
        success: bool,
        truncated: bool = False,
    ) -> None:
        """记录单次流式请求指标; Redis 异常时无缝降级至进程内窗口。"""
        model_key = str(model_id)
        safe_ttft = max(0, int(ttft_ms)) if ttft_ms is not None else None
        sample = MetricSample(
            ttft_ms=safe_ttft,
            total_ms=max(0, int(total_ms)),
            success=bool(success),
            truncated=bool(truncated),
            recorded_at=time.time(),
        )
        self._record_in_memory(model_key, sample)

        redis_key = f"{_METRICS_KEY_PREFIX}{model_key}"
        payload = _serialize_sample(sample)
        try:
            client = get_redis_client()
            async with client.pipeline(transaction=False) as pipe:
                pipe.lpush(redis_key, payload)
                pipe.ltrim(redis_key, 0, self._window_size - 1)
                pipe.expire(redis_key, self._ttl_seconds)
                await pipe.execute()
        except (RedisError, OSError, TimeoutError) as exc:
            logger.warning(
                "Redis 指标写入不可用, 已降级至进程内滑动窗口: model_id=%s err=%s",
                model_key,
                exc,
            )

    async def get_metrics(self, model_id: uuid.UUID | str) -> ModelMetricsSnapshot:
        """获取单个模型的实时聚合指标快照。"""
        key_str = str(model_id)
        results = await self.get_models_metrics([key_str])
        return results[key_str]

    async def get_models_metrics(
        self,
        model_ids: Sequence[uuid.UUID | str],
    ) -> dict[str, ModelMetricsSnapshot]:
        """批量获取多个模型的实时聚合指标快照 (Redis 管道优先, 故障回退进程内窗口)。"""
        unique_keys = list(dict.fromkeys(str(item) for item in model_ids))
        if not unique_keys:
            return {}

        try:
            client = get_redis_client()
            async with client.pipeline(transaction=False) as pipe:
                for key_str in unique_keys:
                    pipe.lrange(f"{_METRICS_KEY_PREFIX}{key_str}", 0, self._window_size - 1)
                raw_batches = cast(list[list[str]], await pipe.execute())

            snapshots: dict[str, ModelMetricsSnapshot] = {}
            for key_str, raw_items in zip(unique_keys, raw_batches, strict=True):
                parsed = [
                    sample
                    for raw_entry in raw_items
                    if (sample := _deserialize_sample(raw_entry)) is not None
                ]
                if not parsed and key_str in self._memory_windows:
                    parsed = list(self._memory_windows[key_str])
                snapshots[key_str] = _aggregate_samples(parsed)
            return snapshots
        except (RedisError, OSError, TimeoutError) as exc:
            logger.warning("Redis 指标读取不可用, 降级至进程内滑动窗口: err=%s", exc)
            return {
                key_str: _aggregate_samples(list(self._memory_windows.get(key_str, ())))
                for key_str in unique_keys
            }


_default_tracker = ModelMetricsTracker()


def get_metrics_tracker() -> ModelMetricsTracker:
    """返回全局默认 LLM 模型指标追踪器实例。"""
    return _default_tracker


def clear_memory_metrics() -> None:
    """清空全局默认指标追踪器的进程内降级缓冲。"""
    _default_tracker.clear_memory()


async def record_model_metrics(
    model_id: uuid.UUID | str,
    *,
    ttft_ms: int | None,
    total_ms: int,
    success: bool,
    truncated: bool = False,
) -> None:
    """向全局默认追踪器写入单次流式调用指标样本。"""
    await _default_tracker.record_sample(
        model_id,
        ttft_ms=ttft_ms,
        total_ms=total_ms,
        success=success,
        truncated=truncated,
    )


async def get_model_metrics(model_id: uuid.UUID | str) -> ModelMetricsSnapshot:
    """从全局默认追踪器读取单个模型指标快照。"""
    return await _default_tracker.get_metrics(model_id)


async def get_models_metrics(
    model_ids: Sequence[uuid.UUID | str],
) -> dict[str, ModelMetricsSnapshot]:
    """从全局默认追踪器批量读取多模型指标快照。"""
    return await _default_tracker.get_models_metrics(model_ids)


__all__ = [
    "MetricSample",
    "ModelMetricsTracker",
    "clear_memory_metrics",
    "get_metrics_tracker",
    "get_model_metrics",
    "get_models_metrics",
    "record_model_metrics",
]
