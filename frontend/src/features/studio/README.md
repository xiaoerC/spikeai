# `frontend/src/features/studio` 目录契约

## 概述

C 端角色创作工坊与 SillyTavern V2/V3 角色卡导入导出特性模块（对应 `/studio` 与 `/studio/:characterId`）。

## 接口契约

- `[StudioPage.tsx:StudioPage]`: 创作工坊主容器，统筹新建与编辑双模式、未登录及非本人权限引导、桌面 12 栏实时预览布局与草稿/发布提交流程。
- `[CharacterFormFields.tsx:CharacterFormFields]`: 结构化人设表单组件，承载基础档案、标签管理与后端流式代理图片上传，并组合叙事提示词分区。
- `[CharacterPromptSection.tsx:CharacterPromptSection]`: 叙事设定、备用开场白动态增删列表、高阶提示词与安全序言 HTML 生成子分区。
- `[StudioPreviewPanel.tsx:StudioPreviewPanel]`: 右侧实时预览面板，同步渲染 3:4 电影海报卡、多开场白与 `<SafeHtml />` 安全序言预览，并在编辑态提供 PNG/JSON 导出与详情跳转。
- `[CardImportPanel.tsx:CardImportPanel]`: SillyTavern V2/V3 PNG 与 JSON 角色卡拖拽导入面板，展示识别规范版本、内嵌单轨世界书落库统计与快捷编辑/详情跳转。
- `[MyCharactersDrawer.tsx:MyCharactersDrawer]`: 基于 `AdaptiveSheet` 的创作者作品管理抽屉，支持状态筛选、发布/私密/草稿切换、封禁态自助发布拦截与 `ConfirmDialog` 软删除确认。
- `[studioConstants.ts:STUDIO_CATEGORIES]`: 创作工坊题材分类、状态徽标与表单转换真源，同步导出 `[studioConstants.ts:createDefaultStudioForm]`、`[studioConstants.ts:detailToStudioForm]`、`[studioConstants.ts:formToCreateRequest]` 与 `[studioConstants.ts:formToUpdateRequest]`。

## 核心不变量

- 全模块零裸 `<button>`、零静态 `style={{`、零原生 `alert`/`confirm`/`prompt`、零未净化 `dangerouslySetInnerHTML`。
- 所有封面与横幅上传一律经后端流式代理接口 `/api/v1/upload/image`，严禁前端直连对象存储。
- 作品被运营置为 `banned` 时禁止创作者自助调用发布状态切换接口，并明确展示审核说明。
