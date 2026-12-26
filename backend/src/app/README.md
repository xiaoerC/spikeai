# `app` 应用主包

FastAPI 异步后端应用根包, 负责集中装配配置、基础设施、数据模型、请求/响应契约与版本化路由。

## 同级源码文件

- `__init__.py`: 包元数据与版本标识导出。
- `config.py`: 基于 `pydantic-settings` 的强类型环境变量配置与生产安全守卫。
- `main.py`: FastAPI 应用工厂 `create_application()`、生命周期管理、中间件与全局异常处理器装配。

## 子目录

- `api/`: 版本化 HTTP / SSE 路由层。
- `core/`: 错误码与异常体系、统一响应信封、SQLAlchemy 2.0 异步数据库引擎与 Redis 客户端管理。
- `models/`: SQLAlchemy 2.0 ORM 声明基类与公共字段混入。
- `schemas/`: Pydantic v2 强类型请求/响应数据契约。
- `services/`: 领域业务服务层目录。
