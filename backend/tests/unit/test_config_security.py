"""应用配置与生产安全基线校验单元测试。"""

from __future__ import annotations

import base64

import pytest
from pydantic import ValidationError

from app.config import Settings

_VALID_FERNET_KEY = base64.urlsafe_b64encode(b"S" * 32).decode("ascii")
_NULL_FERNET_KEY = base64.urlsafe_b64encode(b"\x00" * 32).decode("ascii")
_DEFAULT_ZERO_FERNET_KEY = "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="

_VALID_CLIENT_SECRET = "prod-client-jwt-signing-secret-key-at-least-32-chars"
_VALID_ADMIN_SECRET = "prod-admin-jwt-signing-secret-key-at-least-32-chars"


def _build_production_settings(
    *,
    debug: bool = False,
    allow_fake_ip_proxy_dns: bool = False,
    cors_origins: str = "https://app.spikeai.example,https://admin.spikeai.example",
    jwt_client_secret: str = _VALID_CLIENT_SECRET,
    jwt_admin_secret: str = _VALID_ADMIN_SECRET,
    fernet_keys: str = _VALID_FERNET_KEY,
) -> Settings:
    """基于纯字典构造生产配置实例, 彻底隔离本地 .env 与宿主环境变量。"""
    return Settings.model_validate(
        {
            "APP_ENV": "production",
            "DEBUG": debug,
            "ALLOW_FAKE_IP_PROXY_DNS": allow_fake_ip_proxy_dns,
            "CORS_ORIGINS": cors_origins,
            "JWT_CLIENT_SECRET": jwt_client_secret,
            "JWT_ADMIN_SECRET": jwt_admin_secret,
            "SPIKEAI_FERNET_KEYS": fernet_keys,
        }
    )


def test_production_accepts_strict_secure_configuration() -> None:
    """满足全部安全基线的生产配置应通过校验。"""
    settings = _build_production_settings()

    assert settings.APP_ENV == "production"
    assert settings.DEBUG is False
    assert settings.cors_origin_list == [
        "https://app.spikeai.example",
        "https://admin.spikeai.example",
    ]
    assert settings.fernet_key_list == [_VALID_FERNET_KEY]


def test_production_rejects_debug_enabled() -> None:
    """生产环境开启 DEBUG=True 必须拒绝启动。"""
    with pytest.raises(ValidationError, match="DEBUG"):
        _build_production_settings(debug=True)


def test_production_rejects_fake_ip_proxy_dns_enabled() -> None:
    """生产环境严禁放行本机开发态 TUN Fake-IP 代理域名解析。"""
    with pytest.raises(ValidationError, match="ALLOW_FAKE_IP_PROXY_DNS"):
        _build_production_settings(allow_fake_ip_proxy_dns=True)


@pytest.mark.parametrize(
    "cors_origins",
    [
        "*",
        "https://app.spikeai.example,*",
        "https://*.spikeai.example",
        "",
        "   ",
    ],
)
def test_production_rejects_wildcard_or_empty_cors(cors_origins: str) -> None:
    """生产环境禁止通配 CORS 或空允许源列表。"""
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        _build_production_settings(cors_origins=cors_origins)


def test_production_rejects_identical_client_and_admin_jwt_secrets() -> None:
    """生产环境 C 端与后台 JWT 密钥相同时必须拒绝。"""
    with pytest.raises(ValidationError, match="JWT_CLIENT_SECRET 与 JWT_ADMIN_SECRET"):
        _build_production_settings(
            jwt_client_secret=_VALID_CLIENT_SECRET,
            jwt_admin_secret=_VALID_CLIENT_SECRET,
        )


@pytest.mark.parametrize(
    ("client_secret", "admin_secret"),
    [
        ("short-client-key", _VALID_ADMIN_SECRET),
        (_VALID_CLIENT_SECRET, "short-admin-key"),
        ("change_me_client_jwt_secret_key_at_least_32_characters", _VALID_ADMIN_SECRET),
        (_VALID_CLIENT_SECRET, "change_me_admin_jwt_secret_key_at_least_32_characters"),
    ],
)
def test_production_rejects_weak_or_placeholder_jwt_secrets(
    client_secret: str,
    admin_secret: str,
) -> None:
    """生产环境必须拒绝短于 32 字符或使用默认占位的 JWT 密钥。"""
    with pytest.raises(ValidationError, match="JWT_"):
        _build_production_settings(
            jwt_client_secret=client_secret,
            jwt_admin_secret=admin_secret,
        )


@pytest.mark.parametrize(
    "fernet_keys",
    [
        _DEFAULT_ZERO_FERNET_KEY,
        _NULL_FERNET_KEY,
        f"{_VALID_FERNET_KEY},{_DEFAULT_ZERO_FERNET_KEY}",
        "",
        "not-valid-base64!!!",
        base64.urlsafe_b64encode(b"too-short").decode("ascii"),
    ],
)
def test_production_rejects_default_zero_or_invalid_fernet_keys(
    fernet_keys: str,
) -> None:
    """生产环境必须拒绝全零占位、空值或格式非法的 Fernet 密钥。"""
    with pytest.raises(ValidationError, match="SPIKEAI_FERNET_KEYS"):
        _build_production_settings(fernet_keys=fernet_keys)


def test_development_allows_local_defaults_and_parses_cors_origins() -> None:
    """开发环境允许本地默认配置并正确拆分 CORS 源列表。"""
    settings = Settings.model_validate(
        {
            "APP_ENV": "development",
            "DEBUG": True,
            "CORS_ORIGINS": "http://127.0.0.1:5173, http://localhost:3000 , ",
        }
    )

    assert settings.APP_ENV == "development"
    assert settings.DEBUG is True
    assert settings.cors_origin_list == [
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ]
