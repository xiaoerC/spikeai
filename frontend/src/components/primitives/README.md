# `frontend/src/components/primitives` 目录契约

## 概述

C 端暗夜暖金设计系统的底层交互原语与安全隔离渲染目录。

## 接口契约

- `[Button.tsx:Button]`: 全站唯一允许包裹原生 `<button data-raw-allowed>` 的按钮原语，提供纯白高亮 `primary`、暖金 `amber`、暗夜玻璃 `ghost`、`subtle` 与 `danger` 变体。
- `[AdaptiveSheet.tsx:AdaptiveSheet]`: 四断点自适应面板原语（`>= 768px` 渲染 Radix Dialog 居中弹窗或右侧玻璃抽屉，`< 768px` 渲染 Vaul 手势 BottomSheet），同时导出 `[AdaptiveSheet.tsx:useMediaQuery]` 媒体查询 Hook。
- `[Input.tsx:Input]`: 暗夜暖金表单输入、多行文本 `[Input.tsx:Textarea]`、下拉选择 `[Input.tsx:Select]` 与字段标签 `[Input.tsx:FieldLabel]` 原语。
- `[Card.tsx:SurfaceCard]`: 暗夜浮层卡片容器、状态徽标 `[Card.tsx:Badge]`、加载骨架 `[Card.tsx:Skeleton]` 与统一空态 `[Card.tsx:EmptyState]` 原语。
- `[ConfirmDialog.tsx:ConfirmDialog]`: 基于 `AdaptiveSheet` 的破坏性操作二次确认原语，彻底替代原生 `window.confirm`。
- `[SafeHtml.tsx:SafeHtml]`: 优先使用原生 Sanitizer API 并平滑回退严格白名单 `DOMPurify` Fragment 的轻量富文本安全渲染容器。
- `[SandboxFrame.tsx:SandboxFrame]`: 无 `allow-same-origin` 的 `<iframe sandbox="allow-scripts">` + 严格 CSP 自定义状态面板强隔离沙箱容器，仅经 `event.source` 与实例令牌双向校验的 `postMessage` 同步高度。

## 核心不变量

- `Button` 显式声明 `type="button"` 默认值，杜绝表单内误触提交。
- `SafeHtml` 零裸 `dangerouslySetInnerHTML`，严禁注入 `<script>`、`<iframe>`、`style` 与内联事件。
- `SandboxFrame` 严禁配置 `allow-same-origin`，严禁发起外联或触碰主站凭据。
