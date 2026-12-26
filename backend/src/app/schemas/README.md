# `app.schemas` 请求与响应数据契约层

集中维护全站 Pydantic v2 强类型接口模型, 供 OpenAPI 导出与前端 TypeScript 契约生成使用。

## 同级源码文件

- `__init__.py`: 契约模型统一导出入口。
- `common.py`: 重导出统一响应信封 `ApiResponse` 与分页结构 `PaginatedData`。
- `health.py`: 存活与就绪探针强类型响应模型 (`HealthData`、`ReadyDependency`、`ReadyData`)。
