"""受控图片上传代理响应强类型 Pydantic v2 Schema。

Usage:
    from app.schemas.upload import UploadImageData
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.core.storage import StorageFolder


class UploadImageData(BaseModel):
    """图片流式上传并安全持久化后的响应载荷。"""

    url: str = Field(..., description="受控后端代理访问路径 (/api/v1/upload/files/{object_key})")
    object_key: str = Field(..., description="对象存储内部路径键 ({folder}/{uuid}{ext})")
    folder: StorageFolder = Field(..., description="上传目标分类目录")
    sha256: str = Field(..., min_length=64, max_length=64, description="图片内容 SHA-256 摘要")
    size_bytes: int = Field(..., ge=1, description="图片文件字节大小")
    content_type: str = Field(..., description="经魔数白名单识别的安全 MIME 类型")


__all__ = ["UploadImageData"]
