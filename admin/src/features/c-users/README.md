# `admin/src/features/c-users` 目录契约

## 概述

管理后台 C 端用户分页检索、完整档案只读审计与账号封禁/恢复管控特性目录。

## 接口契约

- `[CUsersPage.tsx:CUsersPage]`: C 端用户治理主页面，提供关键词与状态筛选、双币余额与等级快照表格，以及受 `admin:user:write` 权限码保护的封禁/启用弹窗（含必填审计事由与全端会话吊销提示）。
- `[CUserDetailDrawer.tsx:CUserDetailDrawer]`: C 端用户完整档案抽屉，实时拉取并展示双币钱包余额、创作角色卡数、对话会话数、邀请码、勋章列表与纯文本个人简介。
