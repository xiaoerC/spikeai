# `frontend/src/features/chat-workbench` 目录契约

## 概述

叙梦 Naro C 端三栏剧场对话工作台特性模块，承载流式对话主画布、统一右侧可拖拽 Inspector 与全生态面板装配。

## 接口契约

- `[ChatWorkbenchPage.tsx:ChatWorkbenchPage]`: `/chat` 与 `/chat/:sessionId` 剧场主工作台，编排 IndexedDB 快照加载、三段短事务 SSE 推流与卸载自动中止、消息分叉/回溯/删除、音频条与模型选择。
- `[UnifiedInspectorDock.tsx:UnifiedInspectorDock]`: 统一右侧工作台面板（`>= 1024px` 可拖拽调宽常驻 Dock，`< 1024px` 切换 `AdaptiveSheet`），汇总状态机、主控台、分支树、世界书、Mod、酒馆与角色档案 7 大标签。
- `[SessionPickerLanding.tsx:SessionPickerLanding]`: `/chat` 未指定会话时的真实活跃会话选择与登录引导入口。
- `[WorkbenchMessageDialogs.tsx:WorkbenchMessageDialogs]`: 消息分叉、回溯截断与删除二次确认弹窗组。

## 子目录

- `stream/`: 虚拟滚动阅读流、记忆化消息块注册表、打字机瞬态气泡、输入法安全发送栏与 TTS/BGM 音频条。
- `inspector/`: 6-Tab 纯语义叙事状态机、38 变量主控台、角色档案与透明实时指标模型选择器。
- `dag/`: 基于 `@xyflow/react` + `dagre` 的剧情分支 DAG 拓扑画布与分支时间轴管理器。
- `ecosystem/`: 单轨世界书实时命中与词条管理、Mod 广场/付费购买/优先级矩阵及酒馆预设/防 ReDoS 正则沙箱。
