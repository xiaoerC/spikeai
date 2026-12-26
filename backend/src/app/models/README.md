# `app.models` ORM 数据模型层

基于 SQLAlchemy 2.0 Async 声明式映射管理 PostgreSQL 16 (`pgvector`) 持久化模型, 并向 Alembic 暴露统一的 `Base.metadata`。

## 同级源码文件

- `__init__.py`: 统一导出声明基类、公共混入类以及后续增量注册的业务 ORM 模型。
- `base.py`: 重导出 `Base`, 并定义 `UUIDPrimaryKeyMixin` 与 `TimestampMixin`。
