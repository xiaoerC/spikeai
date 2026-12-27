# `frontend/src/components/layout` 目录契约

## 概述

C 端四断点自适应暗夜暖金主壳层、全局命令搜索弹窗与全局偏好设置弹窗组件目录。

## 接口契约

- `[AppShell.tsx:AppShell]`: 四断点响应式导航壳层（移动端顶栏与底部安全区导航栏、平板端 `64px` 图标轨、桌面端可折叠侧栏；进入 `/chat/:sessionId` 剧场路由时默认收敛为 `64px` 专注图标轨并支持临时展开），提供发现/对话/创作/历史/我的频道导航（`/character-cards` 别名路由同步高亮「历史」）、登录态与实时星元余额展示、全局 `/` 快捷键唤起搜索命令弹窗、全局偏好设置入口以及沉浸专注模式。
- `[SearchCommandModal.tsx:SearchCommandModal]`: 基于 `[../primitives/AdaptiveSheet.tsx:AdaptiveSheet]` 的全局搜索命令弹窗，自动聚焦输入框并执行防抖实时角色检索（回车携带 `?q=` 跳转角色广场），空输入态展示「热门标签」（点击直达 `/?tag=`）与「大家都在看」热门角色直达卡。
- `[UserPreferencesModal.tsx:UserPreferencesModal]`: 基于 `[../primitives/AdaptiveSheet.tsx:AdaptiveSheet]` 的全局偏好设置弹窗，提供内容分区默认策略（全年龄剧情卡 / 全部分区 / 成人绅士卡）、剧场阅读字号与背景遮罩浓度及自动语音播报开关，支持一键恢复默认偏好并实时持久化。

## 核心不变量

- 主内容区保持流体自适应（`min-w-0 flex-1`），严禁硬锁窄屏宽度。
- 所有导航、搜索标签与偏好选项控件统一使用 `[../primitives/Button.tsx:Button]` 原语或 React Router `Link`，移动端底部栏适配 `env(safe-area-inset-bottom)`。
- 仅在已登录态下订阅 `[../../services/userWalletApi.ts:fetchWalletBalance]`，未登录点击触发 `[../../stores/authStore.ts:useAuthStore]` 认证弹窗；搜索命令弹窗仅在开启态拉取 `[../../services/characterApi.ts:fetchCharacters]` 与 `[../../services/characterApi.ts:fetchCharacterMarketSummary]`。

## 副作用

- 读写 `[../../stores/uiStore.ts:useUiStore]` 的侧栏折叠态、专注态、检视面板、全局搜索与偏好弹窗开关及持久化用户偏好，订阅 `[../../stores/authStore.ts:useAuthStore]` 登录态，并监听全局 `/` 键盘快捷键。

## 验证方式

- `pnpm --filter @spikeai/frontend run typecheck`
- `pnpm --filter @spikeai/frontend run lint:ui`
- `pnpm --dir frontend exec vitest run src/components/layout/AppShell.test.tsx`
