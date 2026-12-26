# `app.api.v1.admin` 管理后台 v1 路由层

承载 `/api/v1/admin` 前缀下的运营后台 REST 接口, 全量采用 `JWT_ADMIN_SECRET` + `aud="spikeai:admin"` 物理隔离认证与动态 RBAC 细粒度权限码守卫, 所有响应统一封装在 `ApiResponse[T]` 信封内。

## 同级源码文件

- `[auth.py]`: 后台管理员登录 (`POST /auth/login`)、Refresh Token 轮换 (`POST /auth/refresh`)、登出 (`POST /auth/logout`)、会话资料与动态菜单树 (`GET /auth/me`)、自主改密 (`POST /auth/change-password`)。
- `[rbac.py]`: 组织部门树 CRUD (`/rbac/departments`)、权限树查询 (`/rbac/permissions`)、动态角色 CRUD 与防权限膨胀守卫 (`/rbac/roles`)、管理员账号维护与密码重置 (`/rbac/users`)。
- `[finance.py]`: 资金流水多维分页查询 (`GET /finance/transactions`)、强幂等人工调账 (`POST /finance/adjust`)、防重复反向冲正 (`POST /finance/refund`)。
- `[audit.py]`: 全站不可篡改审计日志只读多维分页检索 (`GET /audit/logs`)。
