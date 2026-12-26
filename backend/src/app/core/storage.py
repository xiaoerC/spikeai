"""后端流式代理对象存储客户端与图片魔数安全校验。

模块导入与客户端实例化阶段严禁发起网络连接; 所有上传图片强制校验体积上限与
PNG/JPEG/WEBP 魔数白名单并按 UUID 重命名落盘或写入 MinIO, 读取路径严格防护目录穿越。

Usage:
    from app.core.storage import ObjectStorageClient, detect_safe_image_type

    mime, ext = detect_safe_image_type(raw_bytes[:16])
    storage = ObjectStorageClient()
    key, sha256_hex, size = await storage.save_image_bytes(raw_bytes, folder="avatars")
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import re
import uuid
from pathlib import Path
from typing import Final, Literal

from minio import Minio
from minio.error import S3Error

from app.config import get_settings
from app.core.errors import (
    BadRequestException,
    NotFoundException,
    ServiceUnavailableException,
)

type StorageFolder = Literal["avatars", "banners", "cards", "chat"]

_ALLOWED_FOLDERS: Final[frozenset[str]] = frozenset({"avatars", "banners", "cards", "chat"})
_SAFE_SEGMENT_RE: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_BYTES_PER_MB: Final[int] = 1024 * 1024

_PNG_MAGIC: Final[bytes] = b"\x89PNG\r\n\x1a\n"
_JPEG_MAGIC: Final[bytes] = b"\xff\xd8\xff"
_RIFF_MAGIC: Final[bytes] = b"RIFF"
_WEBP_BRAND: Final[bytes] = b"WEBP"

_EXT_TO_MIME: Final[dict[str, str]] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

_NOT_FOUND_S3_CODES: Final[frozenset[str]] = frozenset(
    {"NoSuchKey", "NoSuchObject", "NoSuchBucket"}
)


def detect_safe_image_type(header_bytes: bytes) -> tuple[str, str]:
    """按魔数白名单识别安全的图片类型 (仅支持 PNG/JPEG/WEBP), 返回 ``(mime_type, ext)``。

    严格拦截 SVG、HTML、脚本、可执行文件及其他未知格式。
    """
    if not header_bytes:
        raise BadRequestException("上传文件内容为空")

    if header_bytes.startswith(_PNG_MAGIC):
        return "image/png", ".png"

    if header_bytes.startswith(_JPEG_MAGIC):
        return "image/jpeg", ".jpg"

    if (
        len(header_bytes) >= 12
        and header_bytes[:4] == _RIFF_MAGIC
        and header_bytes[8:12] == _WEBP_BRAND
    ):
        return "image/webp", ".webp"

    raise BadRequestException("不支持的文件类型, 仅允许 PNG/JPEG/WEBP 图片")


def _validate_object_key(object_key: str) -> str:
    """校验对象键合法性并阻断路径穿越、反斜杠、空字节与非法目录前缀。"""
    if (
        not object_key
        or "\x00" in object_key
        or "\\" in object_key
        or ":" in object_key
        or object_key.startswith("/")
        or object_key.endswith("/")
    ):
        raise BadRequestException("非法的对象存储路径")

    parts = object_key.split("/")
    if len(parts) < 2 or parts[0] not in _ALLOWED_FOLDERS:
        raise BadRequestException("非法的对象存储路径")

    for segment in parts:
        if segment in {".", ".."} or ".." in segment or not _SAFE_SEGMENT_RE.fullmatch(segment):
            raise BadRequestException("非法的对象存储路径")

    return "/".join(parts)


def _guess_content_type(object_key: str, data: bytes) -> str:
    """优先按文件魔数推断安全 MIME 类型, 必要时回退至受控扩展名映射。"""
    try:
        mime_type, _ = detect_safe_image_type(data[:32])
        return mime_type
    except BadRequestException:
        suffix = Path(object_key).suffix.lower()
        return _EXT_TO_MIME.get(suffix, "application/octet-stream")


class ObjectStorageClient:
    """懒初始化对象存储客户端 (支持 MinIO 与本地磁盘双后端, 零导入期联网副作用)。"""

    def __init__(
        self,
        *,
        minio_client: Minio | None = None,
        local_base_dir: Path | None = None,
    ) -> None:
        self._minio_client: Minio | None = minio_client
        self._local_base_dir: Path | None = local_base_dir
        self._bucket_verified: bool = False

    def _get_minio_client(self) -> Minio:
        """懒初始化并返回 MinIO 客户端实例。"""
        if self._minio_client is None:
            settings = get_settings()
            self._minio_client = Minio(
                settings.MINIO_ENDPOINT,
                access_key=settings.MINIO_ACCESS_KEY,
                secret_key=settings.MINIO_SECRET_KEY,
                secure=settings.MINIO_SECURE,
            )
        return self._minio_client

    def _resolve_local_base_dir(self) -> Path:
        """返回本地存储根目录绝对路径。"""
        if self._local_base_dir is not None:
            return self._local_base_dir.resolve()
        return Path(get_settings().LOCAL_UPLOAD_DIR).resolve()

    def _resolve_local_path(self, safe_key: str) -> Path:
        """将已校验对象键解析为本地路径并执行二次边界 Containment 校验。"""
        base_dir = self._resolve_local_base_dir()
        target = (base_dir / safe_key).resolve()
        if not target.is_relative_to(base_dir):
            raise BadRequestException("非法的对象存储路径")
        return target

    def _write_local_sync(self, safe_key: str, data: bytes) -> None:
        """同步写入本地存储目录, 供线程池卸载调用。"""
        target = self._resolve_local_path(safe_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def _read_local_sync(self, safe_key: str) -> tuple[bytes, str]:
        """同步读取本地存储对象, 缺失时抛出 ``NotFoundException``。"""
        target = self._resolve_local_path(safe_key)
        if not target.is_file():
            raise NotFoundException("请求的文件资源不存在")
        data = target.read_bytes()
        return data, _guess_content_type(safe_key, data)

    def _put_minio_sync(
        self,
        bucket_name: str,
        safe_key: str,
        data: bytes,
        content_type: str,
    ) -> None:
        """同步写入 MinIO 存储桶, 首次写入前按需确保目标桶存在。"""
        client = self._get_minio_client()
        try:
            if not self._bucket_verified:
                if not client.bucket_exists(bucket_name):
                    client.make_bucket(bucket_name)
                self._bucket_verified = True
            client.put_object(
                bucket_name,
                safe_key,
                io.BytesIO(data),
                length=len(data),
                content_type=content_type,
            )
        except (S3Error, OSError) as exc:
            raise ServiceUnavailableException("对象存储写入失败") from exc

    def _get_minio_sync(self, bucket_name: str, safe_key: str) -> tuple[bytes, str]:
        """同步从 MinIO 读取对象并在 ``finally`` 中强制释放连接句柄。"""
        client = self._get_minio_client()
        try:
            response = client.get_object(bucket_name, safe_key)
        except S3Error as exc:
            if exc.code in _NOT_FOUND_S3_CODES:
                raise NotFoundException("请求的文件资源不存在") from exc
            raise ServiceUnavailableException("对象存储读取失败") from exc
        except OSError as exc:
            raise ServiceUnavailableException("对象存储读取失败") from exc

        try:
            data = bytes(response.read())
            header_ct = response.headers.get("Content-Type")
            content_type = (
                str(header_ct) if header_ct else _guess_content_type(safe_key, data)
            )
            return data, content_type
        except (S3Error, OSError) as exc:
            raise ServiceUnavailableException("对象存储读取失败") from exc
        finally:
            response.close()
            response.release_conn()

    async def save_image_bytes(
        self,
        data: bytes,
        *,
        folder: StorageFolder,
    ) -> tuple[str, str, int]:
        """校验图片非空、大小上限与魔数白名单, UUID 重命名后安全持久化。

        返回 ``(object_key, sha256_hex, size_bytes)``。
        """
        if folder not in _ALLOWED_FOLDERS:
            raise BadRequestException("非法的上传目标目录")

        if not data:
            raise BadRequestException("上传图片内容不能为空")

        settings = get_settings()
        max_bytes = settings.MAX_UPLOAD_SIZE_MB * _BYTES_PER_MB
        if len(data) > max_bytes:
            raise BadRequestException(f"上传文件超过大小限制 ({settings.MAX_UPLOAD_SIZE_MB} MB)")

        content_type, ext = detect_safe_image_type(data[:32])
        sha256_hex = hashlib.sha256(data).hexdigest()
        object_key = f"{folder}/{uuid.uuid4().hex}{ext}"

        if settings.STORAGE_BACKEND == "local":
            await asyncio.to_thread(self._write_local_sync, object_key, data)
        else:
            await asyncio.to_thread(
                self._put_minio_sync,
                settings.MINIO_BUCKET_NAME,
                object_key,
                data,
                content_type,
            )

        return object_key, sha256_hex, len(data)

    async def read_object_bytes(self, object_key: str) -> tuple[bytes, str]:
        """按受控对象键安全读取文件内容与 MIME 类型, 阻断目录穿越攻击。"""
        safe_key = _validate_object_key(object_key)
        settings = get_settings()
        if settings.STORAGE_BACKEND == "local":
            return await asyncio.to_thread(self._read_local_sync, safe_key)
        return await asyncio.to_thread(
            self._get_minio_sync,
            settings.MINIO_BUCKET_NAME,
            safe_key,
        )


_default_storage_client: ObjectStorageClient | None = None


def get_storage_client() -> ObjectStorageClient:
    """懒初始化并返回全局默认对象存储客户端实例。"""
    global _default_storage_client
    if _default_storage_client is None:
        _default_storage_client = ObjectStorageClient()
    return _default_storage_client


__all__ = [
    "ObjectStorageClient",
    "StorageFolder",
    "detect_safe_image_type",
    "get_storage_client",
]
