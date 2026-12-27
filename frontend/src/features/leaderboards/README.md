# `frontend/src/features/leaderboards` 目录契约

## 概述

C 端社区风云榜特性目录，承接 `/leaderboards` 页面的总榜 / 月榜 / 周榜时间维度切换，以及角色热度榜、角色畅聊榜与创作者影响力榜的多维度聚合展示。

## 接口契约

- `[LeaderboardsPage.tsx:LeaderboardsPage]`: 社区风云榜主页面组件，复用 `[../market/CharacterPosterCard.tsx:CharacterPosterCard]` 呈现前排金 / 银 / 铜排名角色海报及响应式榜单网格，提供创作者影响力排行榜、加载骨架屏、错误重试与空态引导。

## 核心不变量

- 全量榜单数据类型与请求唯一源自 `@spikeai/api-types`、`[../../services/communityApi.ts:fetchCommunityLeaderboards]` 与 `[../../services/queryKeys.ts:queryKeys]`，严禁手写平行 DTO 或伪造假榜数据。
- 所有交互按钮统一使用 `[../../components/primitives/Button.tsx:Button]`，跳转链接统一使用 React Router `Link` 并杜绝链接嵌套按钮违规，满足零裸 `<button>` 与零静态 `style={{` 规范。
- 角色卡片与创作者榜单均提供直达 `/characters/:id` 与 `/creators/:creatorId` 的有效路由入口。

## 验证方式

- `pnpm --dir frontend exec vitest run src/features/leaderboards/LeaderboardsAndTags.test.tsx`
- `pnpm --filter @spikeai/frontend run lint:ui`
- `pnpm --filter @spikeai/frontend run typecheck`
