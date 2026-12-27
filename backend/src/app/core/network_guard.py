"""集中式 SSRF 出站网络守卫与重定向防绕过钩子。

在服务端发起任意受控外呼、渠道配置校验及处理 3xx 重定向跳转前, 强制校验协议、
凭据、目标 IP 段与全部 DNS 解析记录, 拦截私网、回环、链路本地、保留段及云元数据地址。

Usage:
    import httpx
    from app.core.network_guard import build_safe_redirect_hook, validate_outbound_url_async

    safe_url = await validate_outbound_url_async("https://api.example.com/v1")
    client = httpx.AsyncClient(event_hooks={"response": [build_safe_redirect_hook()]})
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable, Sequence
from typing import Final
from urllib.parse import urljoin, urlsplit

import httpx

from app.config import get_settings
from app.core.errors import ForbiddenException

type HostResolver = Callable[[str], Sequence[str]]
type IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address

_SSRF_BLOCK_MESSAGE: Final[str] = "目标地址被 SSRF 安全策略拦截"
_ALLOWED_SCHEMES: Final[frozenset[str]] = frozenset({"http", "https"})
_OLLAMA_LOCAL_HOSTS: Final[frozenset[str]] = frozenset({"127.0.0.1", "localhost"})
_OLLAMA_LOCAL_PORT: Final[int] = 11434
_DEV_FAKE_IP_V4_NET: Final[ipaddress.IPv4Network] = ipaddress.IPv4Network("198.18.0.0/15")
_DEV_FAKE_IP_V6_NET: Final[ipaddress.IPv6Network] = ipaddress.IPv6Network("fdfe:dcba:9876::/48")
_INTERNAL_HOST_SUFFIXES: Final[tuple[str, ...]] = (
    ".localhost",
    ".local",
    ".internal",
    ".lan",
    ".home.arpa",
)

_BLOCKED_IPV4_NETWORKS: Final[tuple[ipaddress.IPv4Network, ...]] = (
    ipaddress.IPv4Network("0.0.0.0/8"),
    ipaddress.IPv4Network("10.0.0.0/8"),
    ipaddress.IPv4Network("100.64.0.0/10"),
    ipaddress.IPv4Network("127.0.0.0/8"),
    ipaddress.IPv4Network("169.254.0.0/16"),
    ipaddress.IPv4Network("172.16.0.0/12"),
    ipaddress.IPv4Network("192.168.0.0/16"),
    ipaddress.IPv4Network("224.0.0.0/4"),
    ipaddress.IPv4Network("240.0.0.0/4"),
)

_BLOCKED_IPV6_NETWORKS: Final[tuple[ipaddress.IPv6Network, ...]] = (
    ipaddress.IPv6Network("::/128"),
    ipaddress.IPv6Network("::1/128"),
    ipaddress.IPv6Network("fc00::/7"),
    ipaddress.IPv6Network("fe80::/10"),
    ipaddress.IPv6Network("ff00::/8"),
)


def _raise_blocked(reason: str) -> ForbiddenException:
    """构造统一的 SSRF 拦截异常实例。"""
    return ForbiddenException(_SSRF_BLOCK_MESSAGE, details={"reason": reason})


def _parse_ip_literal(value: str) -> IPAddress | None:
    """尝试将主机或解析结果解析为 IPv4/IPv6 地址对象, 非法字面量返回 ``None``。"""
    candidate = value.strip().split("%", 1)[0]
    try:
        return ipaddress.ip_address(candidate)
    except ValueError:
        return None


def _is_dev_fake_ip_allowed(hostname: str, ip_obj: IPAddress) -> bool:
    """非生产且显式开启 ``ALLOW_FAKE_IP_PROXY_DNS`` 时放行 TUN 代理公网域名 Fake-IP。"""
    settings = get_settings()
    if settings.APP_ENV == "production" or not settings.ALLOW_FAKE_IP_PROXY_DNS:
        return False
    lowered = hostname.lower().rstrip(".")
    if "." not in lowered or lowered.endswith(_INTERNAL_HOST_SUFFIXES):
        return False
    if isinstance(ip_obj, ipaddress.IPv4Address):
        return ip_obj in _DEV_FAKE_IP_V4_NET
    return ip_obj in _DEV_FAKE_IP_V6_NET


def _is_blocked_ip(ip_obj: IPAddress) -> bool:
    """判断单个 IP 地址是否落入私网、回环、云元数据或非全局路由禁止网段。"""
    if isinstance(ip_obj, ipaddress.IPv6Address):
        if ip_obj.ipv4_mapped is not None and _is_blocked_ip(ip_obj.ipv4_mapped):
            return True
        if ip_obj.sixtofour is not None and _is_blocked_ip(ip_obj.sixtofour):
            return True
        if ip_obj.teredo is not None:
            server_ip, client_ip = ip_obj.teredo
            if _is_blocked_ip(server_ip) or _is_blocked_ip(client_ip):
                return True
        if any(ip_obj in net for net in _BLOCKED_IPV6_NETWORKS):
            return True
    else:
        if any(ip_obj in net for net in _BLOCKED_IPV4_NETWORKS):
            return True

    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        or not ip_obj.is_global
    )


def _default_resolve_host(hostname: str) -> list[str]:
    """调用系统 ``socket.getaddrinfo`` 解析域名的全部 IPv4/IPv6 记录。"""
    try:
        addr_infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except (OSError, socket.gaierror) as exc:
        raise _raise_blocked("dns_resolution_failed") from exc

    addresses: list[str] = []
    for info in addr_infos:
        sockaddr = info[4]
        if sockaddr and isinstance(sockaddr[0], str):
            addresses.append(sockaddr[0])

    unique_addresses = list(dict.fromkeys(addresses))
    if not unique_addresses:
        raise _raise_blocked("dns_empty_result")
    return unique_addresses


def validate_outbound_url(
    url: str,
    *,
    allow_local_ollama: bool = False,
    resolver: HostResolver | None = None,
) -> str:
    """校验出站 URL 安全性, 违规时抛出 ``ForbiddenException``。

    仅允许 ``http``/``https`` 协议, 禁止内嵌凭据、空主机与受控白名单外的非公网目标。
    若目标为域名, 将解析全部返回 IP 并逐一执行阻断策略。
    """
    normalized = url.strip()
    if not normalized or any(ch.isspace() or ord(ch) < 0x20 for ch in normalized):
        raise _raise_blocked("invalid_url")

    parsed = urlsplit(normalized)
    scheme = parsed.scheme.lower()
    if scheme not in _ALLOWED_SCHEMES:
        raise _raise_blocked("disallowed_scheme")

    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise _raise_blocked("embedded_credentials_forbidden")

    hostname = parsed.hostname
    if not hostname:
        raise _raise_blocked("missing_host")

    try:
        explicit_port = parsed.port
    except ValueError as exc:
        raise _raise_blocked("invalid_port") from exc

    effective_port = (
        explicit_port if explicit_port is not None else (443 if scheme == "https" else 80)
    )

    if (
        allow_local_ollama
        and hostname in _OLLAMA_LOCAL_HOSTS
        and effective_port == _OLLAMA_LOCAL_PORT
    ):
        return normalized

    if hostname == "localhost" or hostname.endswith(".localhost"):
        raise _raise_blocked("loopback_hostname")

    literal_ip = _parse_ip_literal(hostname)
    if literal_ip is not None:
        if _is_blocked_ip(literal_ip):
            raise _raise_blocked("blocked_ip_literal")
        return normalized

    resolve_fn = resolver if resolver is not None else _default_resolve_host
    try:
        resolved_ips = list(resolve_fn(hostname))
    except ForbiddenException:
        raise
    except Exception as exc:
        raise _raise_blocked("dns_resolution_failed") from exc

    if not resolved_ips:
        raise _raise_blocked("dns_empty_result")

    for raw_ip in resolved_ips:
        ip_obj = _parse_ip_literal(raw_ip)
        if ip_obj is None:
            raise _raise_blocked("blocked_resolved_ip")
        if _is_blocked_ip(ip_obj) and not _is_dev_fake_ip_allowed(hostname, ip_obj):
            raise _raise_blocked("blocked_resolved_ip")

    return normalized


async def validate_outbound_url_async(
    url: str,
    *,
    allow_local_ollama: bool = False,
    resolver: HostResolver | None = None,
) -> str:
    """在异步上下文中通过线程池执行出站 URL 校验与 DNS 解析, 避免阻塞事件循环。"""
    return await asyncio.to_thread(
        validate_outbound_url,
        url,
        allow_local_ollama=allow_local_ollama,
        resolver=resolver,
    )


def build_safe_redirect_hook(
    *,
    allow_local_ollama: bool = False,
    resolver: HostResolver | None = None,
) -> Callable[[httpx.Response], Awaitable[None]]:
    """构造 ``httpx.AsyncClient`` 响应钩子, 在跟随 3xx ``Location`` 跳转前复检 SSRF。"""

    async def _guard_redirect(response: httpx.Response) -> None:
        if not (300 <= response.status_code < 400):
            return

        location = response.headers.get("location")
        if not location:
            return

        try:
            base_url = str(response.request.url)
        except RuntimeError:
            base_url = ""

        target_url = urljoin(base_url, location) if base_url else location
        await validate_outbound_url_async(
            target_url,
            allow_local_ollama=allow_local_ollama,
            resolver=resolver,
        )

    return _guard_redirect


__all__ = [
    "HostResolver",
    "build_safe_redirect_hook",
    "validate_outbound_url",
    "validate_outbound_url_async",
]
