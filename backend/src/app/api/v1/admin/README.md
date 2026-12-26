# `app.api.v1.admin` 管理后台 v1 路由层

承载 `/api/v1/admin` 前缀下的运营后台 REST 接口，全量采用 `JWT_ADMIN_SECRET` + `aud="spikeai:admin"` 物理隔离认证与动态 RBAC 细粒度权限码守卫，所有响应统一封装在 `ApiResponse[T]` 信封内。

## 同级源码文件

- `[auth.py:admin_login]`：后台管理员登录、Refresh Token 轮换、登出、会话资料与动态菜单树及自主改密。
- `[dashboard.py:get_dashboard_overview]`：基于真实 SQL 聚合的运营大盘核心指标与近 7 日趋势统计。
- `[rbac.py:list_departments]`：组织部门树 CRUD、权限树查询、动态角色 CRUD 防提权守卫与管理员账号管理。
- `[c_user.py:list_c_users]`：C 端用户档案多维检索、详情查看与封禁踢下线治理。
- `[character.py:list_characters]`：全站角色卡多维筛选、审核详情查看与上架/封禁/退回草稿审核状态机。
- `[chat_ops.py:list_chat_sessions]`：全站会话只读检索与分支感知 DAG 对话记录审计查看。
- `[finance.py:list_finance_transactions]`：资金流水多维分页查询、强幂等人工调账与防重复反向冲正。
- `[llm.py:list_providers]`：加密 LLM 渠道管理、MultiFernet 密钥无停机轮换、防凭据外泄探活、模型目录维护与实时对话沙箱。
- `[tavern.py:list_system_presets]`：系统酒馆预设维护、防 ReDoS 超时正则沙箱与全站世界书可见性风控。
- `[audit.py:list_audit_logs]`：全站不可篡改审计日志只读多维分页检索。
