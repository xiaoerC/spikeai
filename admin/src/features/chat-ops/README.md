# `admin/src/features/chat-ops` 目录契约

## 概述

管理后台全站叙事对话会话检索与分支感知只读消息取证审计特性目录（严格零编辑、零删除）。

## 接口契约

- `[ChatOpsPage.tsx:ChatOpsPage]`: 全站对话会话分页检索页面，支持关键词、用户 UUID、角色卡 UUID 与归档状态筛选，并打开分支感知只读记录抽屉。
- `[ChatTranscriptDrawer.tsx:ChatTranscriptDrawer]`: 分支感知只读对话审计抽屉，支持按剧情分支重新拉取 DAG 消息序列、查看 Token/计费汇总及折叠预览 `thinking_content` 与 `context_trace_json`。
