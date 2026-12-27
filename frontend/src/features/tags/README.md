# `frontend/src/features/tags` 目录契约

## 概述

C 端全站题材分类专题与热门标签目录特性模块，承接 `/tags` 页面的全站公开作品汇总、本地实时关键词筛选、代表封面题材专题卡及热门标签云联动跳转。

## 接口契约

- `[TagsDirectoryPage.tsx:TagsDirectoryPage]`: 题材与标签专题主页面组件，结合 `[../market/marketConstants.ts:getCategoryLabel]` 映射可读中文题材名，渲染代表作品封面背景渐变专题卡（联动 `/?category=...`）与热门标签胶囊云（联动 `/?tag=...`），内置骨架屏、错误重试与空态占位。

## 核心不变量

- 全站题材与标签统计唯一源自 `@spikeai/api-types`、`[../../services/communityApi.ts:fetchCommunityTagsDirectory]` 与 `[../../services/queryKeys.ts:queryKeys]`，严禁手写平行 DTO。
- 所有表单与按钮原语统一复用 `[../../components/primitives/Input.tsx:Input]` 与 `[../../components/primitives/Button.tsx:Button]`，严禁裸 `<button>`、静态 `style={{` 与原生弹窗调用。
- 封面图加载失败时自动回退至暗夜暖金径向光晕与中文首字暗纹，保持文字对比度可读。

## 验证方式

- `pnpm --dir frontend exec vitest run src/features/leaderboards/LeaderboardsAndTags.test.tsx`
- `pnpm --filter @spikeai/frontend run lint:ui`
- `pnpm --filter @spikeai/frontend run typecheck`
