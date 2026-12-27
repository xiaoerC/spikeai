# `frontend/src/features/market` 目录契约

## 概述

C 端角色广场发现页特性目录，承接首页 `/` 的角色卡检索、分类与三态标签筛选、多维排序、3:4 电影感海报网格及分页浏览。

## 接口契约

- `[MarketPage.tsx:MarketPage]`: 角色广场主视图，集成防抖搜索（同步 URL `?q=` 并响应 `naro:focus-market-search` 聚焦事件）、分类胶囊、排序切换、仅看关注鉴权引导、8 张 3:4 骨架屏、空态、错误重试与分页控制。
- `[CharacterPosterCard.tsx:CharacterPosterCard]`: 启用 `@container` 容器查询的 3:4 电影感角色海报卡，支持封面加载失败暗夜暖金首字占位、最多 2 枚标签与 `tabular-nums` 统计指标。
- `[TagFilterSheet.tsx:TagFilterSheet]`: 基于 `[../../components/primitives/AdaptiveSheet.tsx:AdaptiveSheet]` 的三态标签筛选抽屉，支持「忽略 → 包含 → 排除」循环点击与自定义标签录入。
- `[marketConstants.ts:MARKET_CATEGORIES]`: 角色广场题材分类清单，同模块导出排序清单 `[marketConstants.ts:MARKET_SORT_OPTIONS]`、推荐标签 `[marketConstants.ts:MARKET_PRESET_TAGS]`、分类文案映射 `[marketConstants.ts:getCategoryLabel]` 及三态流转纯函数 `[marketConstants.ts:cycleTagTriState]`。

## 核心不变量

- 全模块接口类型派生自 `@spikeai/api-types` 与 `[../../services/characterApi.ts:fetchCharacters]`，严禁手写平行 DTO 或硬编码静态模拟数据。
- 所有交互控件统一使用 `[../../components/primitives/Button.tsx:Button]` 或 React Router `Link`，零裸 `<button>` 与零静态 `style={{`。
- 未登录用户点击「仅看关注」时仅唤起登录弹窗，严禁向后端发送未鉴权 `only_following=true` 请求。

## 验证方式

- `pnpm --filter @spikeai/frontend exec vitest run src/features/market/MarketPage.test.tsx`
- `pnpm --filter @spikeai/frontend run lint:ui`
