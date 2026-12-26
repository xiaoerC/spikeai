# `app.core` 核心基础设施

提供全站统一的错误码与异常体系、响应信封契约、异步数据库与 Redis 连接管理、双端隔离认证与 RBAC 守卫、密钥加密轮换、SSRF 防护、分布式限流、不可篡改审计写入及受控对象存储代理。

## 同级源码文件

- `__init__.py`: 核心模块常用符号重导出。
- `audit.py`: 敏感字段递归脱敏 `sanitize_audit_detail`、请求上下文提取与不可篡改审计日志写入 `record_audit_log`。
- `crypto.py`: 基于 `MultiFernet` 的密钥加解密 `encrypt_secret` / `decrypt_secret`、零停机轮换 `rotate_secret` 与脱敏掩码 `mask_secret`。
- `database.py`: SQLAlchemy 2.0 异步声明基类 `Base` (含命名约定) 与懒初始化连接池管理。
- `errors.py`: 业务错误码枚举 `ErrorCode`、统一异常基类 `AppException` 及语义化子类。
- `network_guard.py`: 集中式 SSRF 出站 URL 校验 `validate_outbound_url` / `validate_outbound_url_async` 与 `httpx` 3xx 重定向防绕过钩子 `build_safe_redirect_hook`。
- `rate_limit.py`: Redis 原子计数优先、支持进程内内存降级桶的异步限流器 `RateLimiter`、`check_rate_limit` 与 FastAPI 依赖 `RateLimitDependency`。
- `redis.py`: 懒初始化异步 Redis 客户端工厂、探活与优雅释放函数。
- `response.py`: 全站唯一响应信封 `ApiResponse[T]`、分页容器 `PaginatedData[T]` 与构造辅助函数。
- `security.py`: 双端独立 `PyJWT` 令牌签发验签、异步 Bcrypt 哈希、`jti` 吊销黑名单 (生产 fail-closed)、`get_current_user` / `get_optional_user` / `get_current_admin` 及动态 RBAC 守卫 `RequirePermission` / `require_super_admin`。
- `storage.py`: 图片魔数白名单校验 `detect_safe_image_type` 与懒初始化双后端对象存储客户端 `ObjectStorageClient` (含路径穿越防护)。
