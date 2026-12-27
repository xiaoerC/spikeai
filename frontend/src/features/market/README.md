# `frontend/src/features/market` 目录契约

## 概述

C 端角色广场发现页特性目录，承接首页 `/` 的剧情/绅士分区导览、关键词与 URL 参数双向检索、单行高密度多维筛选、分组三态标签与精确查找、3:4 电影感海报网格、一键直达对话及累积加载更多浏览。

## 接口契约

- `[MarketPage.tsx:MarketPage]`: 角色广场主视图，集成顶部内容分区条、防抖搜索（双向同步 `?q=` 与 `?tag=` 并响应 `/` 聚焦事件）、多维排序与快捷热门标签横滑条、只看收藏/仅看关注鉴权引导、一键创建会话及多页累积「加载更多」。
- `[MarketZoneStrip.tsx:MarketZoneStrip]`: 顶部三栏内容分区与创作工坊引导条（移动端双列「剧情卡 / 绅士卡」、桌面端三列补充全站计数与「创作角色」纯白 CTA），导出属性契约 `[MarketZoneStrip.tsx:MarketZoneStripProps]`。
- `[CharacterPosterCard.tsx:CharacterPosterCard]`: 启用 `@container` 的 3:4 高密度电影感角色海报卡，采用背景全卡链接与前景交互分离架构，支持 `@创作者` 胶囊筛选、热度与 `18+` 标识、对话/消息/评分统计、`#标签` 点击筛选与 `+N` 溢出角标、桌面端悬停「立即对话」，导出 `[CharacterPosterCard.tsx:CharacterPosterCardProps]`。
- `[TagFilterSheet.tsx:TagFilterSheet]`: 基于 `[../../components/primitives/AdaptiveSheet.tsx:AdaptiveSheet]` 的高级筛选抽屉，支持标签实时搜索与自定义录入、五维分组三态循环切换及创作者昵称 / 角色卡 UUID 精确查找，导出 `[TagFilterSheet.tsx:TagFilterSelection]` 与 `[TagFilterSheet.tsx:TagFilterSheetProps]`。
- `[marketConstants.ts:MARKET_CATEGORIES]`: 角色广场常量、样式表、状态工厂与纯函数工具集，同时导出 `[marketConstants.ts:MARKET_FOCUS_SEARCH_EVENT]`、`[marketConstants.ts:MARKET_PAGE_SIZE]`、`[marketConstants.ts:MARKET_SKELETON_COUNT]`、`[marketConstants.ts:MARKET_SKELETON_KEYS]`、`[marketConstants.ts:MARKET_POSTER_GRID_CLASS]`、`[marketConstants.ts:MARKET_SEARCH_DEBOUNCE_MS]`、`[marketConstants.ts:MARKET_PILL_STYLES]`、`[marketConstants.ts:MARKET_LAYOUT_STYLES]`、`[marketConstants.ts:POSTER_CARD_STYLES]`、`[marketConstants.ts:MARKET_SORT_OPTIONS]`、`[marketConstants.ts:MARKET_FALLBACK_HOT_TAGS]`、`[marketConstants.ts:MARKET_TAG_GROUPS]`、`[marketConstants.ts:MARKET_PRESET_TAGS]`、`[marketConstants.ts:TAG_TRI_STATE_META]`、`[marketConstants.ts:UUID_PATTERN]`、`[marketConstants.ts:DEFAULT_MARKET_FILTERS]`、`[marketConstants.ts:getCategoryLabel]`、`[marketConstants.ts:isValidUuid]`、`[marketConstants.ts:contentZoneToIsNsfw]`、`[marketConstants.ts:getTagTriState]`、`[marketConstants.ts:cycleTagTriState]`、`[marketConstants.ts:filterMarketTagGroups]`、`[marketConstants.ts:extractCustomSelectedTags]`、`[marketConstants.ts:patchMarketSearchParams]`、`[marketConstants.ts:createInitialMarketFilters]`、`[marketConstants.ts:countActiveAdvancedFilters]`、`[marketConstants.ts:hasActiveMarketFilters]`、`[marketConstants.ts:resolveQuickHotTags]`、`[marketConstants.ts:MARKET_AUTH_FILTER_TIPS]`、`[marketConstants.ts:mergeUrlTagIntoFilters]`、`[marketConstants.ts:toggleIncludeTagInFilters]`、`[marketConstants.ts:removeFilterChipFromState]`、`[marketConstants.ts:buildMarketBaseQuery]`、`[marketConstants.ts:buildActiveFilterChips]`、`[marketConstants.ts:dedupeCharactersById]` 及类型 `[marketConstants.ts:TagTriState]`、`[marketConstants.ts:MarketSortValue]`、`[marketConstants.ts:MarketCategoryOption]`、`[marketConstants.ts:MarketSortOption]`、`[marketConstants.ts:MarketTagGroup]`、`[marketConstants.ts:MarketActiveFilterChip]`、`[marketConstants.ts:MarketFilterState]`。

## 核心不变量

- 全模块接口类型与请求均复用 `@spikeai/api-types`、`[../../services/characterApi.ts:fetchCharacters]`、`[../../services/characterApi.ts:fetchCharacterMarketSummary]` 与 `[../../services/chatSessionApi.ts:createChatSession]`，严禁手写平行 DTO 或静态模拟数据。
- 所有交互控件统一使用 `[../../components/primitives/Button.tsx:Button]` 或 React Router `Link`，零裸 `<button>`、零静态 `style={{`、零链接嵌套按钮违规。
- 未登录用户点击「只看收藏」「仅看关注」或「立即对话」时仅唤起登录弹窗，严禁发送未鉴权受保护参数或创建会话请求。

## 验证方式

- `pnpm --dir frontend exec vitest run src/features/market/MarketPage.test.tsx`
- `pnpm --filter @spikeai/frontend run lint:ui`
- `pnpm --filter @spikeai/frontend run typecheck`
