# `app.core` 核心基础设施

提供全站统一的错误码与异常体系、响应信封契约以及无导入副作用的异步数据库与 Redis 连接管理。

## 同级源码文件

- `__init__.py`: 核心模块常用符号重导出。
- `database.py`: SQLAlchemy 2.0 异步声明基类 `Base` (含命名约定) 与懒初始化连接池管理。
- `errors.py`: 业务错误码枚举 `ErrorCode`、统一异常基类 `AppException` 及语义化子类。
- `redis.py`: 懒初始化异步 Redis 客户端工厂、探活与优雅释放函数。
- `response.py`: 全站唯一响应信封 `ApiResponse[T]`、分页容器 `PaginatedData[T]` 与构造辅助函数。
