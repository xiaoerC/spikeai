# `admin/src/features/audit` 目录契约

## 概述

管理后台不可篡改安全审计日志只读检索台特性目录，严格遵循只读核验契约，不提供任何编辑或删除入口。

## 接口契约

- `[AuditLogsPage.tsx:AuditLogsPage]`: 不可篡改安全审计日志多维筛选与服务端分页只读检索页面。
- `[AuditDetailDrawer.tsx:AuditDetailDrawer]`: 单条审计事件完整元信息与格式化 `detail_json` 只读详情抽屉。
