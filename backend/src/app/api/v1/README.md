# `app.api.v1` v1 接口路由层

承载 `/api/v1` 前缀下的全部 REST 与流式端点，所有响应严格封装在 `ApiResponse[T]` 信封内。

## 同级源码文件

- `[router.py:api_v1_router]`：v1 子路由汇总注册入口。
- `[health.py:liveness_probe]`：进程存活探针 (`GET /api/v1/health`) 与核心依赖就绪探针 (`GET /api/v1/ready`)。
- `[auth.py:router]`：C 端认证路由（注册、登录、令牌轮换刷新、登出与改密）。
- `[user.py:router]`：C 端用户资料查看、编辑与邀请统计路由。
- `[wallet.py:router]`：C 端双币钱包余额、流水、每日签到与升序锁防死锁打赏路由。

## 子目录

- `admin/`：运营管理后台独立鉴权路由子包（认证、动态 RBAC、财务治理与只读审计日志）。
