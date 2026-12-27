# `admin/src/features/characters` 目录契约

## 概述

管理后台全站角色卡内容安全审阅、纯文本防 XSS 检查与合规划转（上架/封禁/退回草稿）特性目录。

## 接口契约

- `[CharactersReviewPage.tsx:CharactersReviewPage]`: 全站角色卡分页审阅列表页面，支持关键词、状态、题材分类与 NSFW 分级筛选并打开审阅抽屉。
- `[CharacterReviewDrawer.tsx:CharacterReviewDrawer]`: 角色卡全量字段与指标审阅抽屉，所有富文本与 `prologue_html` 一律以纯文本转义呈现，并在 `admin:character:review` 权限下提供带二次确认的审核结论提交表单。
