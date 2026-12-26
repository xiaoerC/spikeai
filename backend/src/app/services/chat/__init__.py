"""对话会话、6-Tab 叙事状态机、可插拔管线与三段短事务 SSE 编排领域服务包。

Usage:
    from app.services.chat import (
        ChatSessionService,
        NarrativeDeltaFilter,
        orchestrate_chat_stream,
        request_stop_stream,
    )
"""

from __future__ import annotations

from app.services.chat.narrative_defaults import (
    DEFAULT_CONTROL_VARIABLES,
    build_default_narrative_state_payloads,
    merge_control_variables,
    sanitize_semantic_text,
)
from app.services.chat.narrative_engine import (
    NarrativeDeltaFilter,
    merge_narrative_delta,
    serialize_narrative_state_prompt,
    to_narrative_state_data,
)
from app.services.chat.pipeline_runtime import (
    PipelineDependencies,
    PromptMessage,
    build_default_pipeline_dependencies,
)
from app.services.chat.prompt_pipeline import (
    DEFAULT_PIPELINE_STAGES,
    PipelineContext,
    PipelineResult,
    run_prompt_pipeline,
)
from app.services.chat.session_service import ChatSessionService
from app.services.chat.stream_orchestrator import (
    orchestrate_chat_stream,
    prepare_stream_stage1,
    stream_prepared_chat,
)
from app.services.chat.stream_protocol import (
    StreamPreparedContext,
    StreamRuntimeDeps,
    build_default_stream_deps,
    format_sse_event,
    is_stream_aborted,
    mark_stream_aborted,
    request_stop_stream,
)

__all__ = [
    "DEFAULT_CONTROL_VARIABLES",
    "DEFAULT_PIPELINE_STAGES",
    "ChatSessionService",
    "NarrativeDeltaFilter",
    "PipelineContext",
    "PipelineDependencies",
    "PipelineResult",
    "PromptMessage",
    "StreamPreparedContext",
    "StreamRuntimeDeps",
    "build_default_narrative_state_payloads",
    "build_default_pipeline_dependencies",
    "build_default_stream_deps",
    "format_sse_event",
    "is_stream_aborted",
    "mark_stream_aborted",
    "merge_control_variables",
    "merge_narrative_delta",
    "orchestrate_chat_stream",
    "prepare_stream_stage1",
    "request_stop_stream",
    "run_prompt_pipeline",
    "sanitize_semantic_text",
    "serialize_narrative_state_prompt",
    "stream_prepared_chat",
    "to_narrative_state_data",
]
