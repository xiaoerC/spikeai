"""基于 MultiFernet 的对称加密、零停机密钥轮换与脱敏掩码工具。

所有外部模型渠道凭据均经本模块加密后落库, 严禁以明文保存或在日志/响应中回显。

Usage:
    from app.core.crypto import decrypt_secret, encrypt_secret, mask_secret

    token = encrypt_secret("example-api-secret")
    plain = decrypt_secret(token)
    masked = mask_secret(plain)
"""

from __future__ import annotations

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.config import get_settings
from app.core.errors import BadRequestException, ServiceUnavailableException


@lru_cache(maxsize=8)
def _build_multi_fernet(keys: tuple[str, ...]) -> MultiFernet:
    """按密钥序列缓存构建 ``MultiFernet`` 实例, 密钥顺序变更时自动重建。"""
    if not keys:
        raise ServiceUnavailableException("未配置有效的 MultiFernet 加密密钥")

    fernets: list[Fernet] = []
    for raw_key in keys:
        try:
            fernets.append(Fernet(raw_key.encode("ascii")))
        except (UnicodeEncodeError, ValueError, TypeError) as exc:
            raise ServiceUnavailableException("MultiFernet 密钥配置格式无效") from exc
    return MultiFernet(fernets)


def get_multi_fernet() -> MultiFernet:
    """从当前运行配置构建并返回 ``MultiFernet`` 加密器实例。"""
    settings = get_settings()
    return _build_multi_fernet(tuple(settings.fernet_key_list))


def encrypt_secret(plaintext: str) -> str:
    """使用首密钥将明文敏感凭据加密为 URL-safe ASCII 密文。"""
    encrypted = get_multi_fernet().encrypt(plaintext.encode("utf-8"))
    return encrypted.decode("ascii")


def decrypt_secret(ciphertext: str) -> str:
    """使用 ``MultiFernet`` 密钥环解密密文, 解密失败时显式抛出异常。"""
    if not ciphertext:
        raise BadRequestException("密文不能为空")

    try:
        plaintext_bytes = get_multi_fernet().decrypt(ciphertext.encode("ascii"))
        return plaintext_bytes.decode("utf-8")
    except (InvalidToken, UnicodeEncodeError, UnicodeDecodeError, ValueError) as exc:
        raise BadRequestException("密钥密文无效或解密失败") from exc


def rotate_secret(ciphertext: str) -> str:
    """使用 ``MultiFernet.rotate`` 将既有密文无停机重加密至当前首密钥。"""
    if not ciphertext:
        raise BadRequestException("待轮换密文不能为空")

    try:
        rotated = get_multi_fernet().rotate(ciphertext.encode("ascii"))
        return rotated.decode("ascii")
    except (InvalidToken, UnicodeEncodeError, ValueError) as exc:
        raise BadRequestException("密钥密文轮换失败") from exc


def mask_secret(
    secret: str,
    visible_prefix: int = 4,
    visible_suffix: int = 4,
) -> str:
    """将敏感字符串脱敏为仅保留有限前后缀的掩码形式, 避免暴露短密钥原文。"""
    if not secret:
        return ""

    prefix_len = max(0, visible_prefix)
    suffix_len = max(0, visible_suffix)
    if len(secret) <= prefix_len + suffix_len:
        return "****"

    prefix = secret[:prefix_len]
    suffix = secret[-suffix_len:] if suffix_len > 0 else ""
    return f"{prefix}****{suffix}"


__all__ = [
    "decrypt_secret",
    "encrypt_secret",
    "get_multi_fernet",
    "mask_secret",
    "rotate_secret",
]
