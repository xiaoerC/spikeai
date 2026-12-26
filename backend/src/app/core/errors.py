"""全站标准化业务错误码与唯一异常体系。

所有受控业务错误必须抛出 ``AppException`` 或其子类, 由全局异常处理器统一序列化为
``ApiResponse`` JSON 信封返回给客户端。

Usage:
    from app.core.errors import NotFoundException

    raise NotFoundException("角色卡不存在", details={"card_id": "123"})
"""

from __future__ import annotations

from enum import IntEnum


class ErrorCode(IntEnum):
    """全站统一业务状态码定义。"""

    OK = 0
    BAD_REQUEST = 40000
    INSUFFICIENT_BALANCE = 40001
    UNAUTHORIZED = 40100
    FORBIDDEN = 40300
    NOT_FOUND = 40400
    CONFLICT = 40900
    VALIDATION_ERROR = 42200
    RATE_LIMITED = 42900
    INTERNAL_ERROR = 50000
    UPSTREAM_UNAVAILABLE = 50200
    SERVICE_UNAVAILABLE = 50300


type ErrorDetails = dict[str, object] | list[object] | str | None


class AppException(Exception):
    """全站唯一受控业务异常基类。"""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 400,
        error_code: ErrorCode = ErrorCode.BAD_REQUEST,
        details: ErrorDetails = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        self.details = details


class BadRequestException(AppException):
    """客户端请求参数或业务前置条件不合法 (HTTP 400)。"""

    def __init__(
        self,
        message: str = "请求参数不合法",
        *,
        error_code: ErrorCode = ErrorCode.BAD_REQUEST,
        details: ErrorDetails = None,
    ) -> None:
        super().__init__(message, status_code=400, error_code=error_code, details=details)


class InsufficientBalanceException(AppException):
    """账户余额不足 (HTTP 400 / ErrorCode 40001)。"""

    def __init__(
        self,
        message: str = "账户余额不足",
        *,
        details: ErrorDetails = None,
    ) -> None:
        super().__init__(
            message,
            status_code=400,
            error_code=ErrorCode.INSUFFICIENT_BALANCE,
            details=details,
        )


class UnauthorizedException(AppException):
    """未认证或访问令牌无效 (HTTP 401)。"""

    def __init__(
        self,
        message: str = "未认证或登录态已失效",
        *,
        details: ErrorDetails = None,
    ) -> None:
        super().__init__(
            message,
            status_code=401,
            error_code=ErrorCode.UNAUTHORIZED,
            details=details,
        )


class ForbiddenException(AppException):
    """无权访问目标资源 (HTTP 403)。"""

    def __init__(
        self,
        message: str = "无权执行此操作",
        *,
        details: ErrorDetails = None,
    ) -> None:
        super().__init__(
            message,
            status_code=403,
            error_code=ErrorCode.FORBIDDEN,
            details=details,
        )


class NotFoundException(AppException):
    """目标资源不存在 (HTTP 404)。"""

    def __init__(
        self,
        message: str = "请求的资源不存在",
        *,
        details: ErrorDetails = None,
    ) -> None:
        super().__init__(
            message,
            status_code=404,
            error_code=ErrorCode.NOT_FOUND,
            details=details,
        )


class ConflictException(AppException):
    """资源状态冲突或唯一约束冲突 (HTTP 409)。"""

    def __init__(
        self,
        message: str = "资源状态冲突",
        *,
        details: ErrorDetails = None,
    ) -> None:
        super().__init__(
            message,
            status_code=409,
            error_code=ErrorCode.CONFLICT,
            details=details,
        )


class RateLimitedException(AppException):
    """请求频率超出限流阈值 (HTTP 429)。"""

    def __init__(
        self,
        message: str = "请求过于频繁, 请稍后重试",
        *,
        details: ErrorDetails = None,
    ) -> None:
        super().__init__(
            message,
            status_code=429,
            error_code=ErrorCode.RATE_LIMITED,
            details=details,
        )


class UpstreamUnavailableException(AppException):
    """上游外部服务或大模型渠道不可用 (HTTP 502)。"""

    def __init__(
        self,
        message: str = "上游服务暂不可用",
        *,
        details: ErrorDetails = None,
    ) -> None:
        super().__init__(
            message,
            status_code=502,
            error_code=ErrorCode.UPSTREAM_UNAVAILABLE,
            details=details,
        )


class ServiceUnavailableException(AppException):
    """核心基础设施或本服务暂不可用 (HTTP 503)。"""

    def __init__(
        self,
        message: str = "服务暂不可用",
        *,
        details: ErrorDetails = None,
    ) -> None:
        super().__init__(
            message,
            status_code=503,
            error_code=ErrorCode.SERVICE_UNAVAILABLE,
            details=details,
        )


__all__ = [
    "AppException",
    "BadRequestException",
    "ConflictException",
    "ErrorCode",
    "ErrorDetails",
    "ForbiddenException",
    "InsufficientBalanceException",
    "NotFoundException",
    "RateLimitedException",
    "ServiceUnavailableException",
    "UnauthorizedException",
    "UpstreamUnavailableException",
]
