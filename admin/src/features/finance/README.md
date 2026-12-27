# `admin/src/features/finance` 目录契约

## 概述

管理后台全站资金流水账本检索、强幂等人工资金调账与单次防重放反向冲正特性目录。

## 接口契约

- `[FinancePage.tsx:FinancePage]`: 全站不可变资金流水账本服务端分页检索页面，提供多维筛选、权限保护的人工调账入口与扣费单据反向冲正入口。
- `[WalletAdjustModal.tsx:WalletAdjustModal]`: 强幂等人工资金调账弹窗，每次打开生成稳定单次 `Idempotency-Key` 并经二次确认执行调账。
- `[TransactionRefundModal.tsx:TransactionRefundModal]`: 扣费流水单次防重放反向冲正弹窗，展示原流水上下文并经二次确认提交冲正请求。
