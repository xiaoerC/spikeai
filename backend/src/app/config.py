"""SpikeAI v2 强类型应用配置模块。

基于 ``pydantic-settings`` 加载环境变量与 ``.env`` 文件, 并在生产环境下强制执行
安全基线校验 (禁止调试模式、禁止通配 CORS、强制双端 JWT 密钥隔离与长度、禁止默认 Fernet 占位)。

Usage:
    from app.config import get_settings

    settings = get_settings()
    origins = settings.cors_origin_list
"""

from __future__ import annotations

import base64
import binascii
from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_MIN_JWT_SECRET_LENGTH = 32
_FERNET_KEY_RAW_BYTES = 32

_PLACEHOLDER_DB_URL = (
    "postgresql+asyncpg://spikeai_app:change_me_pg_app_password_32chars@127.0.0.1:5432/spikeai_v2"
)
_PLACEHOLDER_MIGRATION_URL = (
    "postgresql+asyncpg://spikeai_migrator:"
    "change_me_pg_migrator_password_32chars@127.0.0.1:5432/spikeai_v2"
)
_PLACEHOLDER_REDIS_URL = "redis://:change_me_redis_password_32chars@127.0.0.1:6379/0"
_PLACEHOLDER_MINIO_ACCESS = "change_me_minio_access_key"
_PLACEHOLDER_MINIO_CRED = "change_me_minio_secret_key_32chars"
_PLACEHOLDER_CLIENT_JWT = "change_me_client_jwt_secret_key_at_least_32_characters"
_PLACEHOLDER_ADMIN_JWT = "change_me_admin_jwt_secret_key_at_least_32_characters"
_PLACEHOLDER_FERNET_KEY = "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="


def _is_weak_or_placeholder_key(value: str, placeholder: str) -> bool:
    """判断密钥是否为空、使用默认占位或未达到最小长度要求。"""
    normalized = value.strip()
    if len(normalized) < _MIN_JWT_SECRET_LENGTH:
        return True
    return normalized == placeholder or normalized.lower().startswith("change_me")


def _validate_production_fernet_keys(keys: list[str]) -> None:
    """校验生产环境 MultiFernet 密钥集合合法性, 禁止占位全零与非法编码。"""
    if not keys:
        msg = "生产环境 SPIKEAI_FERNET_KEYS 不能为空"
        raise ValueError(msg)

    for key in keys:
        if key == _PLACEHOLDER_FERNET_KEY or key.lower().startswith("change_me"):
            msg = "生产环境禁止使用默认或占位 SPIKEAI_FERNET_KEYS"
            raise ValueError(msg)
        try:
            raw = base64.urlsafe_b64decode(key.encode("ascii"))
        except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
            msg = "生产环境 SPIKEAI_FERNET_KEYS 必须是合法的 URL-safe Base64 编码密钥"
            raise ValueError(msg) from exc

        if len(raw) != _FERNET_KEY_RAW_BYTES:
            msg = "生产环境 SPIKEAI_FERNET_KEYS 每个密钥解码后必须为 32 字节"
            raise ValueError(msg)
        if raw in (b"\x00" * _FERNET_KEY_RAW_BYTES, b"0" * _FERNET_KEY_RAW_BYTES):
            msg = "生产环境禁止使用全零占位的 SPIKEAI_FERNET_KEYS"
            raise ValueError(msg)


class Settings(BaseSettings):
    """SpikeAI v2 全局运行配置。"""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # 基础应用信息
    APP_NAME: str = Field(default="SpikeAI", description="服务名称")
    APP_VERSION: str = Field(default="2.0.0", description="服务版本号")
    APP_ENV: Literal["development", "staging", "production", "test"] = Field(
        default="development",
        description="当前运行环境",
    )
    DEBUG: bool = Field(default=False, description="是否开启调试模式")
    LOG_LEVEL: str = Field(default="INFO", description="全局日志级别")

    # CORS 允许源列表 (逗号分隔)
    CORS_ORIGINS: str = Field(
        default="http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:3000,http://localhost:3000",
        description="允许跨域访问的源列表, 以英文逗号分隔",
    )

    # PostgreSQL 16 + pgvector (双账号隔离)
    DATABASE_URL: str = Field(
        default=_PLACEHOLDER_DB_URL,
        description="运行时最小权限异步数据库连接串",
    )
    MIGRATION_DATABASE_URL: str = Field(
        default=_PLACEHOLDER_MIGRATION_URL,
        description="Alembic 迁移专用异步数据库连接串",
    )
    DB_POOL_SIZE: int = Field(default=20, ge=1, le=200, description="数据库连接池常驻大小")
    DB_MAX_OVERFLOW: int = Field(default=10, ge=0, le=200, description="数据库连接池最大溢出连接数")
    DB_POOL_TIMEOUT: int = Field(default=30, ge=1, le=300, description="获取连接超时时间 (秒)")
    DB_ECHO: bool = Field(default=False, description="是否打印 SQL 执行日志")

    # Redis 7
    REDIS_URL: str = Field(
        default=_PLACEHOLDER_REDIS_URL,
        description="Redis 异步连接串",
    )

    # 对象存储与文件上传
    STORAGE_BACKEND: Literal["minio", "local"] = Field(
        default="minio",
        description="对象存储后端类型",
    )
    MINIO_ENDPOINT: str = Field(default="127.0.0.1:9000", description="MinIO 服务地址")
    MINIO_ACCESS_KEY: str = Field(default=_PLACEHOLDER_MINIO_ACCESS, description="MinIO 访问标识")
    MINIO_SECRET_KEY: str = Field(default=_PLACEHOLDER_MINIO_CRED, description="MinIO 访问凭据")
    MINIO_BUCKET_NAME: str = Field(default="spikeai-assets", description="MinIO 存储桶名称")
    MINIO_SECURE: bool = Field(default=False, description="MinIO 是否启用 HTTPS")
    LOCAL_UPLOAD_DIR: str = Field(default="./runtime/uploads", description="本地上传存储目录")
    MAX_UPLOAD_SIZE_MB: int = Field(default=20, ge=1, le=512, description="单文件最大上传体积 (MB)")

    # 安全认证与密钥管理 (C 端与管理后台双密钥隔离 + MultiFernet)
    JWT_CLIENT_SECRET: str = Field(
        default=_PLACEHOLDER_CLIENT_JWT,
        description="C 端用户 JWT 签名密钥",
    )
    JWT_ADMIN_SECRET: str = Field(
        default=_PLACEHOLDER_ADMIN_JWT,
        description="管理后台 JWT 签名密钥",
    )
    JWT_ALGORITHM: str = Field(default="HS256", description="JWT 签名算法")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=60,
        ge=1,
        description="Access Token 有效期 (分钟)",
    )
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(
        default=14,
        ge=1,
        description="Refresh Token 有效期 (天)",
    )
    SPIKEAI_FERNET_KEYS: str = Field(
        default=_PLACEHOLDER_FERNET_KEY,
        description="MultiFernet 加密密钥集合 (英文逗号分隔)",
    )
    ALLOW_FAKE_IP_PROXY_DNS: bool = Field(
        default=False,
        description="仅开发环境启用: 放行本机 TUN 代理为公网域名合成的 Fake-IP (198.18.0.0/15)",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        """解析逗号分隔的 CORS 允许源列表。"""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def fernet_key_list(self) -> list[str]:
        """解析逗号分隔的 MultiFernet 密钥列表。"""
        return [key.strip() for key in self.SPIKEAI_FERNET_KEYS.split(",") if key.strip()]

    @model_validator(mode="after")
    def validate_production_security(self) -> Self:
        """生产环境强安全基线校验。"""
        if self.APP_ENV != "production":
            return self

        if self.DEBUG:
            msg = "生产环境禁止开启 DEBUG=True"
            raise ValueError(msg)

        if self.ALLOW_FAKE_IP_PROXY_DNS:
            msg = "生产环境禁止开启 ALLOW_FAKE_IP_PROXY_DNS=True"
            raise ValueError(msg)

        origins = self.cors_origin_list
        if not origins or any("*" in origin for origin in origins):
            msg = "生产环境 CORS_ORIGINS 不能为空且禁止包含通配符 '*'"
            raise ValueError(msg)

        if _is_weak_or_placeholder_key(self.JWT_CLIENT_SECRET, _PLACEHOLDER_CLIENT_JWT):
            msg = "生产环境 JWT_CLIENT_SECRET 不能使用默认占位且长度不得少于 32 字符"
            raise ValueError(msg)

        if _is_weak_or_placeholder_key(self.JWT_ADMIN_SECRET, _PLACEHOLDER_ADMIN_JWT):
            msg = "生产环境 JWT_ADMIN_SECRET 不能使用默认占位且长度不得少于 32 字符"
            raise ValueError(msg)

        if self.JWT_CLIENT_SECRET.strip() == self.JWT_ADMIN_SECRET.strip():
            msg = "生产环境 JWT_CLIENT_SECRET 与 JWT_ADMIN_SECRET 必须严格隔离, 禁止相同"
            raise ValueError(msg)

        _validate_production_fernet_keys(self.fernet_key_list)
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """返回全局缓存的配置单例。"""
    return Settings()


__all__ = ["Settings", "get_settings"]
