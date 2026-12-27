# `frontend/src/features/creators` 目录契约

## 概述

C 端创作者公开主页特性模块（路由 `/creators/:creatorId`），承接创作者 Hero 档案卡、关注互动与本人创作工坊直达、核心统计指标概览条，以及支持热门/最新本地排序、标签联动广场筛选与一键悬停开聊的 3:4 公开作品海报墙。

## 接口契约

- `[CreatorProfilePage.tsx:CreatorProfilePage]`: 创作者公开主页主视图，负责拉取公开创作者档案与已上架角色卡列表、顶部快捷返回角色广场与社区排行榜、未登录关注鉴权引导、已登录关注乐观更新与服务端回填、本人主页切换「进入创作工坊」CTA、核心统计指标展示、公开作品本地排序与空态/加载骨架屏/404 错误重试态处理。

## 核心不变量

- 全部接口类型与请求均唯一复用 `@spikeai/api-types`、`[../../services/communityApi.ts:fetchCreatorPublicProfile]`、`[../../services/characterApi.ts:toggleFollowCreator]` 与 `[../../services/chatSessionApi.ts:createChatSession]`，严禁手写平行 DTO。
- 全模块严格遵循 C 端 UI 红线：零裸 `<button>`、零静态 `style={{`、零原生弹窗、零写死窄屏壳层与零显式 `any`。
- 未登录用户点击「关注」或「立即对话」时仅唤起登录弹窗，严禁向后端发送未鉴权写请求；访问本人主页时隐藏关注按钮并展示「进入创作工坊」主入口。

## 验证方式

- `pnpm --dir frontend exec biome check --write src/features/creators`
- `pnpm --filter @spikeai/frontend run typecheck`
- `pnpm --filter @spikeai/frontend run lint:ui`
- `pnpm --dir frontend exec vitest run src/features/creators/CreatorProfilePage.test.tsx`
