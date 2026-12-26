# `app.services.chat` 对话与叙事管线领域服务包

承载 C 端角色对话的会话管理、38 变量主控台、6-Tab 纯语义叙事状态机、可插拔提示词装配管线及三段短事务 SSE 流式编排引擎。

## 同级源码文件

- `[narrative_defaults.py:DEFAULT_CONTROL_VARIABLES]`：38 项默认主控变量基线、`[narrative_defaults.py:merge_control_variables]` 规整合并与 `[narrative_defaults.py:sanitize_semantic_text]` 纯语义净化工具。
- `[narrative_engine.py:NarrativeDeltaFilter]`：流式 `<narrative_delta>` 剥离状态机、`[narrative_engine.py:merge_narrative_delta]` 6-Tab 语义状态合并器与 `[narrative_engine.py:serialize_narrative_state_prompt]` 提示词摘要序列化器。
- `[pipeline_runtime.py:PipelineDependencies]`：跨模块依赖 Protocol、`[pipeline_runtime.py:build_tavern_context_input]` 酒馆上下文映射与 `[pipeline_runtime.py:build_default_pipeline_dependencies]` 默认运行时适配器。
- `[prompt_pipeline.py:run_prompt_pipeline]`：六步可插拔叙事管线调度器（`[prompt_pipeline.py:DEFAULT_PIPELINE_STAGES]`），按序执行变量合并、世界书召回、Mod 注入、状态机摘要、输入侧受控正则与酒馆提示词装配。
- `[session_state_service.py:update_session_control_panel]`：会话归属校验、消息软删（`[session_state_service.py:delete_session_message]`）以及带乐观锁校验的主控台与 6-Tab 状态机读写（`[session_state_service.py:update_session_narrative_state]`）。
- `[session_service.py:ChatSessionService]`：会话生命周期 CRUD、开场白初始化与分支祖先链消息查询门面服务。
- `[stream_protocol.py:StreamPreparedContext]`：SSE 帧编码（`[stream_protocol.py:format_sse_event]`）、Redis/本地 Abort 中止总线（`[stream_protocol.py:request_stop_stream]`）、LLM 网关默认绑定（`[stream_protocol.py:build_default_stream_deps]`）与分片/计费辅助。
- `[stream_settlement.py:settle_stage3_success]`：Stage 3 独立短事务落盘、6-Tab 状态机增量同步、按实耗退差与异常全额退款（`[stream_settlement.py:refund_stage3_failure]`）。
- `[stream_orchestrator.py:orchestrate_chat_stream]`：三段短事务 SSE 流式对话编排引擎（`[stream_orchestrator.py:prepare_stream_stage1]` 短事务冻结与占位、零 DB 连接推流 `[stream_orchestrator.py:stream_prepared_chat]`）。
