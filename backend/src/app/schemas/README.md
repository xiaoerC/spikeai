# `app.schemas` 请求与响应数据契约层

集中维护全站 Pydantic v2 强类型接口模型，供 OpenAPI 导出与 `@spikeai/api-types` 自动类型生成使用。

## 同级源码文件

- `[common.py:ApiResponse]`：重导出统一响应信封 `ApiResponse` 与分页结构 `PaginatedData`。
- `[health.py:HealthData]`：存活与就绪探针强类型响应模型。
- `[auth.py:AuthTokenData]`：C 端注册、登录、令牌轮换、登出与改密契约。
- `[user.py:UserProfileData]`：C 端用户资料与邀请概览契约。
- `[wallet.py:WalletBalanceData]`：C 端双币钱包余额、流水、每日签到与打赏契约。
- `[admin_auth.py:AdminMeResponse]`：管理后台登录、刷新、改密与动态菜单树契约。
- `[admin_rbac.py:RoleOut]`：管理后台组织部门树、权限树、动态角色与管理员管理契约。
- `[admin_finance.py:AdminWalletTransactionOut]`：管理后台财务流水、人工调账与反向冲正契约。
- `[admin_audit.py:AuditLogOut]`：不可篡改审计日志只读响应契约。
