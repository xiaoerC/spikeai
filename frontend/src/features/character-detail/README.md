# `frontend/src/features/character-detail` 目录契约

## 概述

C 端角色详情页与社区互动特性模块（路由 `/characters/:characterId`），承接 3:4 海报展示、硬核设定体量统计条、双轨序幕安全渲染、开场白切换开聊、点赞收藏评分、关注与打赏创作者、真实打赏排行榜、链接分享、SillyTavern V3 导出及可排序楼中楼评论。

## 接口契约

- `[CharacterDetailPage.tsx:CharacterDetailPage]`: 角色详情主页面，采用桌面 12-col 双栏与移动单栏流体布局，负责详情查询、硬核设定体量统计条、双轨安全序幕渲染、开场白切换发起会话、标签跳转广场筛选、折叠档案以及挂载打赏榜与评论区。
- `[CharacterHeroCard.tsx:CharacterHeroCard]`: 左侧粘性英雄海报卡，整合 3:4 封面与 `18+ 分级` 标记、纯白主 CTA、点赞/收藏/1–5 星评分、真实创作者粉丝卡与关注、打赏触发及联动缓存失效、分享链接复制及 V3 PNG/JSON 导出。
- `[CharacterTipLeaderboard.tsx:CharacterTipLeaderboard]`: 真实资金流水打赏排行榜组件，展示累计获赏汇总徽标与按打赏额降序排列的支持者榜单及优雅空态。
- `[CharacterCommentSection.tsx:CharacterCommentSection]`: 分页评论与楼中楼回复模块，支持最新/最早排序切换、玩家等级/创作者等级/已打赏徽标展示、回复目标切换以及经 `ConfirmDialog` 二次确认的安全删评。
- `[TipCreatorDialog.tsx:TipCreatorDialog]`: 基于 `AdaptiveSheet` 的创作者打赏弹窗，支持星元/月华双币种、快捷或自定义金额、90/10 分成透明说明与幂等键防重提交。

## 核心不变量

- 轻量角色序言唯一通过 `SafeHtml` 安全净化渲染；包含 `<style`、`<script` 或 `data-interactive` 的互动序幕一律转交无 `allow-same-origin` 严格 CSP 的 `SandboxFrame` 隔离渲染，严禁裸用 `dangerouslySetInnerHTML`。
- 未登录用户触发点赞、收藏、评分、关注、打赏、开聊或评论时统一唤起 `useAuthStore.openAuthModal('login')`，不向后端发送无效写请求。
- 创作者粉丝数、设定字数、世界书词条数、打赏榜单与评论徽标全部直连后端真实契约字段，打赏成功后联动失效详情、打赏榜与评论区缓存，零写死模拟数值。
