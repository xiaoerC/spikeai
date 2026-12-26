# `frontend/src/components/primitives` 目录契约

## 概述

C 端暗夜暖金设计系统的底层交互原语目录。

## 接口契约

- `[Button.tsx:Button]`: 全站唯一允许包裹原生 `<button data-raw-allowed>` 的按钮原语，提供纯白高亮 `primary`、暖金 `amber`、暗夜玻璃 `ghost`、`subtle` 与 `danger` 变体。
- `[AdaptiveSheet.tsx:AdaptiveSheet]`: 四断点自适应面板原语（`>= 768px` 渲染 Radix Dialog 居中弹窗或右侧玻璃抽屉，`< 768px` 渲染 Vaul 手势 BottomSheet），同时导出 `[AdaptiveSheet.tsx:useMediaQuery]` 媒体查询 Hook。

## 核心不变量

- `Button` 显式声明 `type="button"` 默认值，杜绝表单内误触提交。
- `useMediaQuery` 在卸载时必定注销 `matchMedia` 监听，无内存泄漏。

## 副作用

- `useMediaQuery` 监听浏览器 `window.matchMedia` 视口断点变化；Radix Dialog 与 Vaul Drawer 在打开时挂载 Portal 并锁定背景滚动。

## 验证方式

- `pnpm --filter @spikeai/frontend run lint:ui`
- `pnpm --filter @spikeai/frontend run check:biome`
