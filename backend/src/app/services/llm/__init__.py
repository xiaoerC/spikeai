"""多协议 LLM 网关领域服务包导出入口。

Usage:
    from app.services.llm import (
        LLMMessage,
        LLMStreamChunk,
        ResolvedLLMTarget,
        calculate_actual_cost,
        resolve_llm_target,
        stream_llm_completion,
    )
"""

from __future__ import annotations

from app.services.llm.clients import close_shared_http_clients, get_shared_http_client
from app.services.llm.gateway import (
    LLMMessage,
    LLMStreamChunk,
    ResolvedLLMTarget,
    calculate_actual_cost,
    resolve_llm_target,
    stream_llm_completion,
)
from app.services.llm.metrics_tracker import (
    ModelMetricsTracker,
    clear_memory_metrics,
    get_model_metrics,
    get_models_metrics,
    record_model_metrics,
)
from app.services.llm.provider_service import list_public_models, validate_provider_probe
from app.services.llm.think_parser import ThinkStreamParser

__all__ = [
    "LLMMessage",
    "LLMStreamChunk",
    "ModelMetricsTracker",
    "ResolvedLLMTarget",
    "ThinkStreamParser",
    "calculate_actual_cost",
    "clear_memory_metrics",
    "close_shared_http_clients",
    "get_model_metrics",
    "get_models_metrics",
    "get_shared_http_client",
    "list_public_models",
    "record_model_metrics",
    "resolve_llm_target",
    "stream_llm_completion",
    "validate_provider_probe",
]
