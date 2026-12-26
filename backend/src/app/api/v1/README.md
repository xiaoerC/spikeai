# `app.api.v1` v1 接口路由层

承载 `/api/v1` 前缀下的全部 REST 与流式端点, 所有响应严格封装在 `ApiResponse[T]` 信封内。

## 同级源码文件

- `__init__.py`: 导出 `api_v1_router` 聚合路由。
- `health.py`: 进程存活探针 (`GET /api/v1/health`) 与核心依赖就绪探针 (`GET /api/v1/ready`)。
- `router.py`: v1 子路由汇总注册入口。
