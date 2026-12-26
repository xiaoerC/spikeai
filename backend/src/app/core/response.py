"""全站唯一 API 响应信封与分页数据结构。

Usage:
    from app.core.response import ApiResponse, ok

    return ok(data={"status": "ok"}, request_id="req-001")
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.core.errors import ErrorCode


class ApiResponse[T](BaseModel):
    """全站统一 JSON 响应信封。"""

    code: int = Field(default=int(ErrorCode.OK), description="业务状态码, 0 表示成功")
    message: str = Field(default="ok", description="响应消息描述")
    data: T | None = Field(default=None, description="业务响应数据载荷")
    request_id: str | None = Field(default=None, description="请求链路追踪 ID")


class PaginatedData[T](BaseModel):
    """标准分页载荷模型。"""

    items: list[T] = Field(default_factory=list, description="当前页数据列表")
    total: int = Field(default=0, ge=0, description="符合条件的总记录数")
    page: int = Field(default=1, ge=1, description="当前页码 (从 1 开始)")
    page_size: int = Field(default=20, ge=1, description="单页记录条数")
    has_more: bool = Field(default=False, description="是否存在下一页数据")


def ok[T](
    data: T | None = None,
    message: str = "ok",
    request_id: str | None = None,
) -> ApiResponse[T]:
    """构造标准成功响应信封。"""
    return ApiResponse[T](
        code=int(ErrorCode.OK),
        message=message,
        data=data,
        request_id=request_id,
    )


def fail[T](
    error_code: ErrorCode,
    message: str,
    *,
    data: T | None = None,
    request_id: str | None = None,
) -> ApiResponse[T]:
    """构造标准失败响应信封。"""
    return ApiResponse[T](
        code=int(error_code),
        message=message,
        data=data,
        request_id=request_id,
    )


__all__ = ["ApiResponse", "PaginatedData", "fail", "ok"]
