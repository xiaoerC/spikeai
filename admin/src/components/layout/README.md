# `admin/src/components/layout` 目录契约

## 概述

SpikeAI 运营管理后台 Ant Design Pro 风格外壳组件目录。

## 接口契约

- `[AdminShell.tsx:AdminShell]`: 左侧可折叠运营导航栏、顶部工具栏（侧栏切换、明暗主题切换与页面标题）及自适应内容区主壳层。

## 核心不变量

- 全量导航与操作按钮均采用 Ant Design `<Button>`，禁止裸写 `<button>` 或静态内联 `style={{`。
- 导航项聚焦 SpikeAI 核心运营治理域（系统总览、角色卡审核、用户与钱包、模型网关、审计日志）。

## 副作用

- 读写 `[../../stores/uiStore.ts:useUiStore]` 状态并触发 React Router 导航。

## 验证方式

- `pnpm --filter @spikeai/admin run lint:ui`
- `pnpm --filter @spikeai/admin run typecheck`
