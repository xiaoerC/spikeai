# `admin/src/features/llm` 目录契约

## 概述

管理后台多协议加密 LLM 渠道治理、规范化模型目录维护与真实上游单轮对话沙箱特性目录。所有凭据严格遵循脱敏掩码回显、MultiFernet 零停机密钥轮换与 SSRF `network_guard` 防护约束。

## 接口契约

- `[LLMProvidersPage.tsx:LLMProvidersPage]`: LLM 治理主页面，提供「加密上游渠道 / 规范化模型目录 / 真实对话沙箱」多视图切换、全站密钥轮换二次确认及渠道连通性探活。
- `[ProviderFormModal.tsx:ProviderFormModal]`: 加密 LLM 渠道新增与编辑弹窗，编辑态仅展示脱敏掩码且密码框默认留空保持原密文不变，内置自定义请求头 JSON 校验与 SSRF 基址提示。
- `[ModelCatalogTab.tsx:ModelCatalogTab]`: 规范化模型目录筛选表格与模型增删改工作台，支持按所属渠道、启用态与公开态多维检索。
- `[LLMSandboxTab.tsx:LLMSandboxTab]`: 真实上游模型单轮对话测试沙箱，展示正文回复、可折叠思考链、Token 消耗统计与真实请求延迟。
