"""SpikeAI v2 FastAPI 异步应用入口与工厂装配。

负责装配 ``lifespan`` 资源释放、纯 ASGI ``RequestIDMiddleware``、CORS 策略、
v1 聚合路由以及统一输出 ``ApiResponse`` 的全局异常处理器。

Usage:
    # 本地开发启动:
    # cd backend && uv run uvicorn app.main:app --reload --port 8080
    from app.main import app, create_application
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.v1.router import api_v1_router
from app.config import get_settings
from app.core.database import dispose_engine
from app.core.errors import AppException, ErrorCode
from app.core.redis import close_redis_client
from app.core.response import ApiResponse, fail

logger = logging.getLogger(__name__)

_REQUEST_ID_HEADER: Final[str] = "X-Request-ID"
_REQUEST_ID_HEADER_BYTES: Final[bytes] = b"x-request-id"
_MAX_REQUEST_ID_LENGTH: Final[int] = 128

_HTTP_STATUS_TO_ERROR_CODE: Final[dict[int, ErrorCode]] = {
    status.HTTP_400_BAD_REQUEST: ErrorCode.BAD_REQUEST,
    status.HTTP_401_UNAUTHORIZED: ErrorCode.UNAUTHORIZED,
    status.HTTP_403_FORBIDDEN: ErrorCode.FORBIDDEN,
    status.HTTP_404_NOT_FOUND: ErrorCode.NOT_FOUND,
    status.HTTP_409_CONFLICT: ErrorCode.CONFLICT,
    status.HTTP_422_UNPROCESSABLE_CONTENT: ErrorCode.VALIDATION_ERROR,
    status.HTTP_429_TOO_MANY_REQUESTS: ErrorCode.RATE_LIMITED,
    status.HTTP_502_BAD_GATEWAY: ErrorCode.UPSTREAM_UNAVAILABLE,
    status.HTTP_503_SERVICE_UNAVAILABLE: ErrorCode.SERVICE_UNAVAILABLE,
}


def _sanitize_request_id(raw: str | None) -> str:
    """校验传入的 ``X-Request-ID``, 不合法或为空时生成新的 UUID 十六进制标识。"""
    if raw is not None:
        candidate = raw.strip()
        if (
            0 < len(candidate) <= _MAX_REQUEST_ID_LENGTH
            and candidate.isascii()
            and candidate.isprintable()
        ):
            return candidate
    return uuid.uuid4().hex


def _extract_request_id(request: Request) -> str | None:
    """优先从 ``request.state`` 提取链路追踪 ID, 退化读取请求头。"""
    state_value = getattr(request.state, "request_id", None)
    if isinstance(state_value, str) and state_value:
        return state_value
    header_value = request.headers.get(_REQUEST_ID_HEADER)
    return _sanitize_request_id(header_value) if header_value else None


def _request_id_headers(request_id: str | None) -> dict[str, str]:
    """构造附加 ``X-Request-ID`` 的响应头字典。"""
    return {_REQUEST_ID_HEADER: request_id} if request_id else {}


class RequestIDMiddleware:
    """纯 ASGI 链路追踪中间件 (零流式缓冲开销, 兼容 SSE)。

    读取或生成 ``X-Request-ID``, 注入 ``request.state.request_id`` 并透传至响应头。
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming: str | None = None
        for header_name, header_value in scope.get("headers", ()):
            if header_name.lower() == _REQUEST_ID_HEADER_BYTES:
                incoming = header_value.decode("latin-1")
                break

        request_id = _sanitize_request_id(incoming)
        state = scope.setdefault("state", {})
        if isinstance(state, dict):
            state["request_id"] = request_id

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers[_REQUEST_ID_HEADER] = request_id
            await send(message)

        await self.app(scope, receive, send_with_request_id)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """应用生命周期钩子: 输出启动信息并在停机时优雅释放 DB 与 Redis 连接池。"""
    settings = get_settings()
    logger.info(
        "SpikeAI 后端服务启动完成: service=%s version=%s env=%s",
        settings.APP_NAME,
        settings.APP_VERSION,
        settings.APP_ENV,
    )
    try:
        yield
    finally:
        await dispose_engine()
        await close_redis_client()
        logger.info("SpikeAI 后端服务已优雅关闭并释放外部连接池")


def _register_exception_handlers(application: FastAPI) -> None:
    """注册统一输出 ``ApiResponse`` 信封的全局异常处理器。"""

    @application.exception_handler(AppException)
    async def handle_app_exception(request: Request, exc: Exception) -> JSONResponse:
        if not isinstance(exc, AppException):
            raise exc
        request_id = _extract_request_id(request)
        payload = fail(
            exc.error_code,
            exc.message,
            data=exc.details,
            request_id=request_id,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=payload.model_dump(mode="json"),
            headers=_request_id_headers(request_id),
        )

    @application.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: Exception) -> JSONResponse:
        if not isinstance(exc, StarletteHTTPException):
            raise exc
        request_id = _extract_request_id(request)
        error_code = _HTTP_STATUS_TO_ERROR_CODE.get(
            exc.status_code,
            ErrorCode.INTERNAL_ERROR if exc.status_code >= 500 else ErrorCode.BAD_REQUEST,
        )
        message = exc.detail if isinstance(exc.detail, str) else "HTTP 请求处理失败"
        payload: ApiResponse[None] = fail(error_code, message, data=None, request_id=request_id)
        headers = dict(exc.headers or {})
        headers.update(_request_id_headers(request_id))
        return JSONResponse(
            status_code=exc.status_code,
            content=payload.model_dump(mode="json"),
            headers=headers,
        )

    @application.exception_handler(RequestValidationError)
    async def handle_validation_exception(request: Request, exc: Exception) -> JSONResponse:
        if not isinstance(exc, RequestValidationError):
            raise exc
        settings = get_settings()
        request_id = _extract_request_id(request)
        validation_items: list[dict[str, object]] | None = None
        if settings.APP_ENV != "production" or settings.DEBUG:
            validation_items = [
                {
                    "loc": list(item.get("loc", ())),
                    "msg": str(item.get("msg", "")),
                    "type": str(item.get("type", "")),
                }
                for item in exc.errors()
            ]
        payload = fail(
            ErrorCode.VALIDATION_ERROR,
            "请求参数校验失败",
            data=validation_items,
            request_id=request_id,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=payload.model_dump(mode="json"),
            headers=_request_id_headers(request_id),
        )

    @application.exception_handler(Exception)
    async def handle_unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
        settings = get_settings()
        request_id = _extract_request_id(request)
        logger.exception("未捕获服务端异常 [request_id=%s]", request_id, exc_info=exc)
        debug_data: dict[str, str] | None = None
        if settings.DEBUG and settings.APP_ENV != "production":
            debug_data = {
                "exception": type(exc).__name__,
                "detail": str(exc),
            }
        payload = fail(
            ErrorCode.INTERNAL_ERROR,
            "服务器内部错误",
            data=debug_data,
            request_id=request_id,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=payload.model_dump(mode="json"),
            headers=_request_id_headers(request_id),
        )


def create_application() -> FastAPI:
    """构建并装配 FastAPI 应用实例。"""
    settings = get_settings()
    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        debug=settings.DEBUG,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # 后注册的中间件位于最外层: RequestIDMiddleware 包裹 CORSMiddleware
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[_REQUEST_ID_HEADER],
    )
    application.add_middleware(RequestIDMiddleware)

    _register_exception_handlers(application)
    application.include_router(api_v1_router)

    return application


app = create_application()

__all__ = ["RequestIDMiddleware", "app", "create_application", "lifespan"]
