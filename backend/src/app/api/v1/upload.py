"""后端流式对象存储代理上传与受控读取 REST API 路由。

浏览器严禁直连 MinIO; 所有上传图片流式分块读取并提前拦截超体积载荷, 经魔数白名单校验后落库。

Usage:
    from app.api.v1.upload import read_upload_bytes_limited, router as upload_router
"""

from __future__ import annotations

from typing import Annotated, Final

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile

from app.config import get_settings
from app.core.audit import extract_request_id
from app.core.errors import BadRequestException
from app.core.rate_limit import RateLimitDependency
from app.core.response import ApiResponse, ok
from app.core.security import get_current_user
from app.core.storage import StorageFolder, detect_safe_image_type, get_storage_client
from app.models.user import User
from app.schemas.upload import UploadImageData

router = APIRouter(prefix="/upload", tags=["upload"])

_READ_CHUNK_BYTES: Final[int] = 64 * 1024
_BYTES_PER_MB: Final[int] = 1024 * 1024


def _request_id(request: Request) -> str | None:
    """提取请求链路追踪 ID, 空值归一为 None。"""
    rid = extract_request_id(request)
    return rid or None


async def read_upload_bytes_limited(file: UploadFile, *, max_size_mb: int | None = None) -> bytes:
    """流式分块读取上传文件并在超出 MAX_UPLOAD_SIZE_MB 时提前中止释放句柄。"""
    limit_mb = max_size_mb if max_size_mb is not None else get_settings().MAX_UPLOAD_SIZE_MB
    max_bytes = limit_mb * _BYTES_PER_MB
    chunks: list[bytes] = []
    total = 0
    try:
        while True:
            chunk = await file.read(_READ_CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise BadRequestException(f"上传文件超过大小限制 ({limit_mb} MB)")
            chunks.append(chunk)
    finally:
        await file.close()
    if total == 0:
        raise BadRequestException("上传文件内容不能为空")
    return b"".join(chunks)


@router.post(
    "/image",
    response_model=ApiResponse[UploadImageData],
    summary="受控流式上传图片至对象存储",
    dependencies=[
        Depends(RateLimitDependency("upload:image", max_requests=30, window_seconds=60))
    ],
)
async def upload_image(
    request: Request,
    _current_user: Annotated[User, Depends(get_current_user)],
    file: Annotated[UploadFile, File(description="待上传图片文件 (仅允许 PNG/JPEG/WEBP)")],
    folder: Annotated[StorageFolder, Form(description="存储分类目录")] = "avatars",
) -> ApiResponse[UploadImageData]:
    """流式校验体积上限与图片魔数白名单, UUID 重命名存储并返回受控代理访问路径。"""
    raw_bytes = await read_upload_bytes_limited(file)
    content_type, _ext = detect_safe_image_type(raw_bytes[:32])
    object_key, sha256_hex, size_bytes = await get_storage_client().save_image_bytes(
        raw_bytes, folder=folder
    )
    return ok(
        data=UploadImageData(
            url=f"/api/v1/upload/files/{object_key}",
            object_key=object_key,
            folder=folder,
            sha256=sha256_hex,
            size_bytes=size_bytes,
            content_type=content_type,
        ),
        message="图片上传成功",
        request_id=_request_id(request),
    )


@router.get(
    "/files/{folder}/{filename:path}",
    response_class=Response,
    responses={
        200: {
            "description": "图片二进制流",
            "content": {
                "image/png": {},
                "image/jpeg": {},
                "image/webp": {},
            },
        }
    },
    summary="受控代理读取已存储静态图片资源",
)
async def serve_uploaded_file(folder: str, filename: str) -> Response:
    """经对象存储路径穿越守卫读取文件并附带强缓存与 nosniff 安全头。"""
    data, mime = await get_storage_client().read_object_bytes(f"{folder}/{filename}")
    return Response(
        content=data,
        media_type=mime,
        headers={
            "Cache-Control": "public, max-age=86400",
            "X-Content-Type-Options": "nosniff",
        },
    )


__all__ = ["read_upload_bytes_limited", "router"]
