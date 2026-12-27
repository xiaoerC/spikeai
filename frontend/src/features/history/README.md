# `frontend/src/features/history` 目录契约

## 概述

C 端历史对话与续玩工作台模块，聚合「上次停在这里」续玩 Hero、近 7 日对话活跃柱状图、关键词实时检索、活跃/归档状态筛选以及时间线与 3:4 海报网格双视图管理。

## 接口契约

- `[HistoryPage.tsx:HistoryPage]`: 历史对话与续玩工作台主页面，未登录态展示登录引导并唤起 `AuthModal`，已登录态并行加载 `fetchChatSessionActivity` 与 `fetchChatSessions`，提供实时检索、三态归档筛选（活跃会话 / 包含已归档 / 仅看已归档）、时间线与海报网格切换，以及会话置顶/重命名/归档/删除后的双缓存失效。
- `[HistoryActivityHero.tsx:HistoryActivityHero]`: 顶部双卡 Hero 概览组件，左侧展示「最近 · 上次停在这里」续玩入口或无会话探索引导，右侧使用离散 Tailwind 高度类渲染「本周对话」近 7 日柱状图及活跃/归档计数。
- `[SessionRowCard.tsx:SessionRowCard]`: 时间线列表模式的单条会话行卡片，展示角色头像与元指标，支持内联重命名及置顶/归档/删除操作栏。
- `[SessionPosterGridCard.tsx:SessionPosterGridCard]`: 海报网格模式的 3:4 竖版会话卡片，展示角色封面渐变底图、置顶/归档徽标、消息数与活跃时间，并在链接外部提供「继续对话」主按钮与快捷操作按钮。

## 核心不变量

- 全模块类型唯一源自 `@spikeai/api-types` 与 `[../../services/chatSessionApi.ts:fetchChatSessionActivity]` / `[../../services/chatSessionApi.ts:fetchChatSessions]`。
- 全模块严格遵循 C 端 UI 红线：零裸 `<button>`、零静态或动态 `style={{`、零原生弹窗与零嵌套交互元素。
- 变更会话（置顶、重命名、归档、删除）成功后必须同步失效 `queryKeys.sessions()` 与 `queryKeys.sessionActivity()`。

## 验证方式

- `pnpm --dir frontend exec vitest run src/features/history/HistoryPage.test.tsx`
- `pnpm --filter @spikeai/frontend run typecheck`
- `pnpm --filter @spikeai/frontend run lint:ui`
