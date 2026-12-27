# `admin/src/features` 目录契约

## 概述

运营管理后台按业务域内聚的登录鉴权与 9 大核心运营治理模块目录。

## 子目录

- `[audit/](audit/README.md)`: 不可篡改安全审计日志只读检索台与脱敏详情抽屉。
- `[auth/](auth/README.md)`: 后台独立登录与管理员自主改密。
- `[c-users/](c-users/README.md)`: C 端用户档案检索、详情抽屉与封禁/踢下线治理。
- `[characters/](characters/README.md)`: 全站角色卡分页检索、纯文本安全审阅与上下架审核。
- `[chat-ops/](chat-ops/README.md)`: 全站对话会话运维与分支感知只读消息审计。
- `[dashboard/](dashboard/README.md)`: 实时 SQL 聚合运营大盘、基础设施探针与近 7 日趋势卡片。
- `[finance/](finance/README.md)`: 不可变资金流水账本、强幂等人工调账与单次防重放反向冲正。
- `[llm/](llm/README.md)`: 加密 LLM 渠道治理、密钥零停机轮换、探活、规范化模型目录与真实对话沙箱。
- `[rbac/](rbac/README.md)`: 组织部门树、动态角色授权树、只读权限目录与管理员账号维护。
- `[tavern/](tavern/README.md)`: 系统酒馆预设、0.2s 防 ReDoS 正则安全沙箱与全站世界书风控。
