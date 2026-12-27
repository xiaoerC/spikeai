# `frontend/src/features/profile` 目录契约

## 概述

C 端个人中心、CSO 双币钱包（星元 / 月华）、7 天周期每日签到、邀请裂变统计与不可变资金流水账本特性模块。

## 接口契约

- `[ProfilePage.tsx:ProfilePage]`: 个人中心与 CSO 钱包主页面，未登录态展示权益引导与登录 CTA，已登录态以 12 列均衡 Bento Grid 聚合档案成长、双币余额签到、专属邀请入口与资金流水面板。
- `[WalletCheckinCard.tsx:WalletCheckinCard]`: 双币余额展示与 7 天周期每日签到状态卡片，承接星元与月华余额渲染及幂等签到触发。
- `[WalletLedgerPanel.tsx:WalletLedgerPanel]`: 只追加不可变资金流水账本组件，支持按币种（全部 / 星元 / 月华）筛选、分页及余额快照展示。
- `[ProfileEditSheet.tsx:ProfileEditSheet]`: 基于 `AdaptiveSheet` 的个人资料编辑抽屉，支持流式代理上传头像并同步更新 `useAuthStore` 与 `queryKeys.me()` 缓存。
