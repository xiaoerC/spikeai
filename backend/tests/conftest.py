"""后端测试共享 Fixtures。

提供基于 ``httpx.AsyncClient`` 与 ``ASGITransport(app=app)`` 的零网络异步测试客户端。
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
from httpx import ASGITransport

from app.main import app


@pytest.fixture
async def async_client() -> AsyncIterator[httpx.AsyncClient]:
    """返回直接挂载至 ASGI 应用的异步 HTTP 测试客户端。"""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        yield client
