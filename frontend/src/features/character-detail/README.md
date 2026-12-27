# `frontend/src/features/character-detail` 目录契约

## 概述

C 端角色详情页与社区互动特性模块（路由 `/characters/:characterId`），承接 3:4 海报展示、安全序言渲染、开场白切换开聊、点赞收藏评分、关注与打赏创作者、SillyTavern V3 导出及分页楼中楼评论。

## 接口契约

- `[CharacterDetailPage.tsx:CharacterDetailPage]`: 角色详情主页面，采用桌面 12-col 双栏与移动单栏流体布局，负责详情查询、安全序言展示、开场白切换发起会话以及人设世界观折叠档案。
- `[CharacterHeroCard.tsx:CharacterHeroCard]`: 左侧粘性英雄海报卡，整合 3:4 封面、纯白主 CTA、点赞/收藏/1–5 星评分、真实创作者粉丝卡与关注、打赏触发及 V3 PNG/JSON 导出。
- `[CharacterCommentSection.tsx:CharacterCommentSection]`: 分页评论与楼中楼回复模块，支持回复目标切换以及经 `ConfirmDialog` 二次确认的安全删评。
- `[TipCreatorDialog.tsx:TipCreatorDialog]`: 基于 `AdaptiveSheet` 的创作者打赏弹窗，支持星元/月华双币种、快捷或自定义金额、90/10 分成透明说明与幂等键防重提交。

## 核心不变量

- 角色序言富文本唯一通过 `SafeHtml` 安全净化渲染，严禁裸用 `dangerouslySetInnerHTML`。
- 未登录用户触发点赞、收藏、评分、关注、打赏、开聊或评论时统一唤起 `useAuthStore.openAuthModal('login')`，不向后端发送无效写请求。
- 创作者粉丝数、点赞收藏数与评论总数全部直连后端真实契约字段，零写死模拟数值。
