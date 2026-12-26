"""核心基础设施单元测试: SSRF 网络守卫、异步限流器与受控对象存储客户端。"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from httpx import ASGITransport
from minio.error import S3Error
from redis.exceptions import ConnectionError as RedisConnectionError

from app.config import Settings
from app.core import network_guard, rate_limit, storage
from app.core.errors import (
    AppException,
    BadRequestException,
    ForbiddenException,
    NotFoundException,
    RateLimitedException,
    ServiceUnavailableException,
)


def _make_storage_settings(
    *,
    backend: str = "local",
    local_dir: Path | None = None,
    max_upload_mb: int = 1,
) -> Settings:
    return Settings.model_validate(
        {
            "APP_ENV": "test",
            "STORAGE_BACKEND": backend,
            "LOCAL_UPLOAD_DIR": str(local_dir or "./runtime/test_uploads"),
            "MAX_UPLOAD_SIZE_MB": max_upload_mb,
            "MINIO_ENDPOINT": "127.0.0.1:9000",
            "MINIO_BUCKET_NAME": "spikeai-test",
        }
    )


# ---------------------------------------------------------------------------
# 1. app.core.network_guard
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "blocked_url",
    [
        "",
        "   ",
        "file:///etc/passwd",
        "ftp://93.184.216.34/data",
        "gopher://127.0.0.1:6379/_INFO",
        "http:///no-host",
        "https://user:pass@93.184.216.34/v1",
        "https://93.184.216.34/v1\r\nInjected: 1",
        "http://127.0.0.1/admin",
        "http://localhost/admin",
        "http://sub.localhost/admin",
        "http://10.0.0.5/internal",
        "http://172.16.0.1/internal",
        "http://192.168.1.1/router",
        "http://169.254.169.254/latest/meta-data/",
        "http://100.64.0.1/cgnat",
        "http://100.100.100.200/latest/meta-data/",
        "http://0.0.0.0/",
        "http://224.0.0.1/",
        "http://[::1]/",
        "http://[fc00::1]/",
        "http://[fe80::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://[::ffff:169.254.169.254]/latest/meta-data/",
        "http://127.0.0.1:11434/api/chat",
        "http://localhost:11434/v1",
    ],
)
def test_network_guard_blocks_unsafe_urls_by_default(blocked_url: str) -> None:
    """默认策略下应阻断全部非法协议、内嵌凭据、私网、回环、元数据与未授权本机地址。"""
    with pytest.raises(ForbiddenException, match="SSRF"):
        network_guard.validate_outbound_url(blocked_url)


def test_network_guard_allows_public_and_controlled_local_ollama() -> None:
    """公网目标应放行, 受控本机 Ollama 仅在白名单开启且端口为 11434 时放行。"""
    public_ip_url = "https://93.184.216.34/v1/chat/completions"
    assert network_guard.validate_outbound_url(public_ip_url) == public_ip_url

    domain_url = "https://api.example.com/v1"
    assert (
        network_guard.validate_outbound_url(domain_url, resolver=lambda _h: ["93.184.216.34"])
        == domain_url
    )

    # 域名解析结果中混入任一私网 IP 必须整体拦截
    with pytest.raises(ForbiddenException):
        network_guard.validate_outbound_url(
            "https://dual.example.com/v1",
            resolver=lambda _h: ["93.184.216.34", "10.0.0.8"],
        )

    # 解析为空或异常时 fail-closed
    with pytest.raises(ForbiddenException):
        network_guard.validate_outbound_url("https://empty.example.com", resolver=lambda _h: [])

    # 受控本地 Ollama 白名单放行规则
    ollama_ip = "http://127.0.0.1:11434/api/chat"
    ollama_host = "http://localhost:11434/v1"
    assert network_guard.validate_outbound_url(ollama_ip, allow_local_ollama=True) == ollama_ip
    assert network_guard.validate_outbound_url(ollama_host, allow_local_ollama=True) == ollama_host

    # 开启 Ollama 白名单时, 非 11434 端口或云元数据仍须拦截
    with pytest.raises(ForbiddenException):
        network_guard.validate_outbound_url("http://127.0.0.1:6379", allow_local_ollama=True)
    with pytest.raises(ForbiddenException):
        network_guard.validate_outbound_url("http://localhost:8080", allow_local_ollama=True)
    with pytest.raises(ForbiddenException):
        network_guard.validate_outbound_url(
            "http://169.254.169.254:11434/latest/meta-data/",
            allow_local_ollama=True,
        )


async def test_network_guard_async_and_safe_redirect_hook() -> None:
    """异步校验与 httpx 3xx 重定向钩子应在实际发起内网跳转前拦截 SSRF 绕过。"""
    resolved = await network_guard.validate_outbound_url_async(
        "https://api.example.com/v1",
        resolver=lambda _h: ["93.184.216.34"],
    )
    assert resolved == "https://api.example.com/v1"

    visited_urls: list[str] = []

    def _malicious_redirect_handler(request: httpx.Request) -> httpx.Response:
        visited_urls.append(str(request.url))
        if request.url.host == "93.184.216.34":
            return httpx.Response(
                302,
                headers={"Location": "http://169.254.169.254/latest/meta-data/"},
            )
        return httpx.Response(200, text="should-never-be-reached")

    hook = network_guard.build_safe_redirect_hook(resolver=lambda _h: ["93.184.216.34"])
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(_malicious_redirect_handler),
        follow_redirects=True,
        event_hooks={"response": [hook]},
    ) as client:
        with pytest.raises(ForbiddenException, match="SSRF"):
            await client.get("https://93.184.216.34/start")

    assert visited_urls == ["https://93.184.216.34/start"]

    # 合法公网 302 跳转应正常通过
    def _safe_redirect_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(302, headers={"Location": "https://93.184.216.34/new"})
        return httpx.Response(200, text="ok")

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(_safe_redirect_handler),
        follow_redirects=True,
        event_hooks={"response": [hook]},
    ) as client:
        resp = await client.get("https://93.184.216.34/old")
        assert resp.status_code == 200
        assert resp.text == "ok"


# ---------------------------------------------------------------------------
# 2. app.core.rate_limit
# ---------------------------------------------------------------------------


async def test_rate_limiter_redis_atomic_counter(monkeypatch: pytest.MonkeyPatch) -> None:
    """Redis 可用时应调用 INCR + EXPIRE 并在超限时抛出 RateLimitedException。"""
    counts: dict[str, int] = {}
    expirations: dict[str, int] = {}

    fake_redis = AsyncMock()

    async def _incr(key: str) -> int:
        counts[key] = counts.get(key, 0) + 1
        return counts[key]

    async def _expire(key: str, seconds: int) -> bool:
        expirations[key] = seconds
        return True

    fake_redis.incr.side_effect = _incr
    fake_redis.expire.side_effect = _expire
    monkeypatch.setattr(rate_limit, "get_redis_client", lambda: fake_redis)

    limiter = rate_limit.RateLimiter()
    await limiter.check("auth:login", "203.0.113.10", max_requests=2, window_seconds=60)
    await limiter.check("auth:login", "203.0.113.10", max_requests=2, window_seconds=60)
    with pytest.raises(RateLimitedException):
        await limiter.check("auth:login", "203.0.113.10", max_requests=2, window_seconds=60)

    assert expirations == {"rate_limit:auth:login:203.0.113.10": 60}


async def test_rate_limiter_memory_fallback_and_fastapi_dependency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Redis 不可用时应降级内存桶限流, 并在 FastAPI 依赖中按 X-Forwarded-For 首段生效。"""
    rate_limit.clear_memory_buckets()
    broken_redis = AsyncMock()
    broken_redis.incr.side_effect = RedisConnectionError("redis offline")
    monkeypatch.setattr(rate_limit, "get_redis_client", lambda: broken_redis)

    mini_app = FastAPI()

    @mini_app.exception_handler(AppException)
    async def _handle_app_exc(_req: Any, exc: AppException) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"message": exc.message})

    @mini_app.post(
        "/login",
        dependencies=[
            Depends(rate_limit.RateLimitDependency("auth:login", max_requests=2, window_seconds=60))
        ],
    )
    async def _login() -> dict[str, bool]:
        return {"ok": True}

    transport = ASGITransport(app=mini_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        headers = {"X-Forwarded-For": "198.51.100.88, 10.0.0.1"}
        assert (await client.post("/login", headers=headers)).status_code == 200
        assert (await client.post("/login", headers=headers)).status_code == 200
        assert (await client.post("/login", headers=headers)).status_code == 429

        # 不同客户端 IP 独立计数不受影响
        other_headers = {"X-Forwarded-For": "198.51.100.99"}
        assert (await client.post("/login", headers=other_headers)).status_code == 200

    # 清空内存桶后恢复配额
    rate_limit.clear_memory_buckets()
    await rate_limit.check_rate_limit(
        "auth:login",
        "198.51.100.88",
        max_requests=1,
        window_seconds=60,
    )
    rate_limit.clear_memory_buckets()


# ---------------------------------------------------------------------------
# 3. app.core.storage
# ---------------------------------------------------------------------------


def test_detect_safe_image_type_whitelist() -> None:
    """魔数白名单仅放行 PNG/JPEG/WEBP, 严禁 SVG/HTML/可执行文件与未知载荷。"""
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
    jpeg_bytes = b"\xff\xd8\xff\xe0" + b"\x00" * 16
    webp_bytes = b"RIFF\x24\x00\x00\x00WEBP" + b"\x00" * 8

    assert storage.detect_safe_image_type(png_bytes) == ("image/png", ".png")
    assert storage.detect_safe_image_type(jpeg_bytes) == ("image/jpeg", ".jpg")
    assert storage.detect_safe_image_type(webp_bytes) == ("image/webp", ".webp")

    for malicious in (
        b"",
        b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>",
        b"<!DOCTYPE html><html><body>xss</body></html>",
        b"\x7fELF\x02\x01\x01\x00",
        b"MZ\x90\x00\x03\x00\x00\x00",
        b"GIF89a\x01\x00\x01\x00",
        b"RIFF\x24\x00\x00\x00WAVE",
    ):
        with pytest.raises(BadRequestException):
            storage.detect_safe_image_type(malicious)


async def test_storage_local_backend_roundtrip_limits_and_path_traversal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """本地存储模式应完成校验、UUID 重命名、SHA-256 计算、读取及路径穿越阻断。"""
    settings = _make_storage_settings(backend="local", local_dir=tmp_path, max_upload_mb=1)
    monkeypatch.setattr(storage, "get_settings", lambda: settings)

    # 实例化期不触发任何 MinIO 连接
    client = storage.ObjectStorageClient()
    assert client._minio_client is None

    png_payload = b"\x89PNG\r\n\x1a\n" + b"payload-bytes-for-avatar"
    object_key, sha256_hex, size_bytes = await client.save_image_bytes(
        png_payload,
        folder="avatars",
    )

    assert object_key.startswith("avatars/")
    assert object_key.endswith(".png")
    assert sha256_hex == hashlib.sha256(png_payload).hexdigest()
    assert size_bytes == len(png_payload)

    loaded_bytes, content_type = await client.read_object_bytes(object_key)
    assert loaded_bytes == png_payload
    assert content_type == "image/png"

    # 空文件、超体积与非法文件类型均拦截
    with pytest.raises(BadRequestException):
        await client.save_image_bytes(b"", folder="avatars")
    with pytest.raises(BadRequestException):
        oversized_png = b"\x89PNG\r\n\x1a\n" + b"0" * (1024 * 1024 + 1)
        await client.save_image_bytes(oversized_png, folder="cards")
    with pytest.raises(BadRequestException):
        await client.save_image_bytes(b"<svg></svg>", folder="banners")

    # 路径穿越与非法对象键拦截
    for evil_key in (
        "",
        "../secret.png",
        "avatars/../cards/evil.png",
        "/etc/passwd",
        "avatars\\evil.png",
        "avatars/a\x00.png",
        "unknown/test.png",
        "C:/Windows/win.ini",
    ):
        with pytest.raises(BadRequestException):
            await client.read_object_bytes(evil_key)

    # 合法键但文件缺失 -> 404
    with pytest.raises(NotFoundException):
        await client.read_object_bytes("avatars/00000000000000000000000000000000.png")


async def test_storage_minio_backend_closes_response_and_maps_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """MinIO 模式应自动建桶、读取后强制释放响应连接并正确映射 S3 错误。"""
    settings = _make_storage_settings(backend="minio", max_upload_mb=2)
    monkeypatch.setattr(storage, "get_settings", lambda: settings)

    fake_minio = MagicMock()
    fake_minio.bucket_exists.return_value = False

    fake_response = MagicMock()
    webp_payload = b"RIFF\x18\x00\x00\x00WEBP" + b"body"
    fake_response.read.return_value = webp_payload
    fake_response.headers = {"Content-Type": "image/webp"}
    fake_minio.get_object.return_value = fake_response

    client = storage.ObjectStorageClient(minio_client=fake_minio)
    object_key, sha256_hex, size_bytes = await client.save_image_bytes(
        webp_payload,
        folder="chat",
    )

    assert object_key.startswith("chat/")
    assert object_key.endswith(".webp")
    assert sha256_hex == hashlib.sha256(webp_payload).hexdigest()
    assert size_bytes == len(webp_payload)
    fake_minio.make_bucket.assert_called_once_with("spikeai-test")
    fake_minio.put_object.assert_called_once()

    data, mime = await client.read_object_bytes(object_key)
    assert data == webp_payload
    assert mime == "image/webp"
    fake_response.close.assert_called_once()
    fake_response.release_conn.assert_called_once()

    # S3 NoSuchKey -> NotFoundException
    fake_minio.get_object.side_effect = S3Error(
        code="NoSuchKey",
        message="missing",
        resource=object_key,
        request_id="req-1",
        host_id="host-1",
        response=MagicMock(),
    )
    with pytest.raises(NotFoundException):
        await client.read_object_bytes(object_key)

    # S3 服务端异常 -> ServiceUnavailableException
    fake_minio.get_object.side_effect = S3Error(
        code="InternalError",
        message="boom",
        resource=object_key,
        request_id="req-2",
        host_id="host-1",
        response=MagicMock(),
    )
    with pytest.raises(ServiceUnavailableException):
        await client.read_object_bytes(object_key)
