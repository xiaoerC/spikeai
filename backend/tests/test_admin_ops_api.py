"""管理后台运营中枢 (仪表盘、用户治理、角色审核、对话审计、LLM 渠道与酒馆监管) 单元测试。

纯单元隔离测试: 不依赖外部 PostgreSQL / Redis / 公网访问, 覆盖:
- 动态 RBAC 权限不足返回 403 与双端 JWT 物理隔离 (C 端 JWT 访问后台返回 401)
- 实时仪表盘聚合与 C 端用户禁用递增 token_version、吊销刷新令牌与审计闭环
- 角色卡关键词筛选 count 与列表查询共享一致 WHERE 条件、审核状态流转与审计
- 分支感知只读对话审计 get_chat_transcript 正确展开 DAG 分支与有序消息
- LLM 渠道防 SSRF (私网/元数据返回 403)、MultiFernet 加密与掩码隔离、零停机密钥轮换、
  安全探活仅用库中地址防重定向绕过、真实单轮沙箱测试 (Mock HTTP)
- 系统酒馆预设 CRUD 与 is_default 互斥、ReDoS 恶意正则 0.2s 超时熔断及世界书可见性治理
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi import APIRouter, FastAPI
from httpx import ASGITransport
from sqlalchemy.dialects import postgresql

from app.api.v1.admin.c_user import router as c_user_router
from app.api.v1.admin.character import router as character_router
from app.api.v1.admin.chat_ops import router as chat_ops_router
from app.api.v1.admin.dashboard import router as dashboard_router
from app.api.v1.admin.llm import router as llm_router
from app.api.v1.admin.tavern import router as tavern_router
from app.config import get_settings
from app.core import crypto as crypto_mod
from app.core.crypto import decrypt_secret, encrypt_secret, mask_secret
from app.core.database import get_async_db
from app.core.errors import ErrorCode
from app.core.network_guard import build_safe_redirect_hook
from app.core.security import create_client_access_token, get_current_admin
from app.main import RequestIDMiddleware, _register_exception_handlers
from app.models.admin import AdminPermission, AdminRole, AdminUser, AuditLog
from app.models.character import Character, CharacterMetrics
from app.models.chat import ChatMessage, ChatSession, StoryBranch
from app.models.llm import LLMModel, LLMProvider
from app.models.tavern import TavernPreset
from app.models.user import User
from app.models.world_book import WorldBook
from app.services import admin_content_service, admin_llm_service


class _FakeResult:
    """轻量 SQLAlchemy Execute Result 桩对象。"""

    def __init__(
        self,
        *,
        scalar: Any = None,
        scalars: list[Any] | None = None,
        rows: list[Any] | None = None,
        one_row: Any = None,
    ) -> None:
        self._scalar = scalar
        self._scalars = scalars if scalars is not None else []
        self._rows = rows if rows is not None else []
        self._one_row = one_row

    def scalar_one_or_none(self) -> Any:
        return self._scalar

    def scalar_one(self) -> Any:
        return self._scalar

    def one(self) -> Any:
        return self._one_row

    def one_or_none(self) -> Any:
        return self._one_row

    def scalars(self) -> _FakeResult:
        return self

    def all(self) -> list[Any]:
        return self._rows if self._rows else self._scalars


class _FakeAsyncSession:
    """队列驱动的异步会话桩, 用于断言 SQL 条件、审计落盘、删除与事务提交。"""

    def __init__(self, execute_results: list[_FakeResult] | None = None) -> None:
        self._queue: list[_FakeResult] = list(execute_results or [])
        self.added: list[Any] = []
        self.deleted: list[Any] = []
        self.executed_stmts: list[Any] = []
        self.commit_count: int = 0
        self.flush_count: int = 0

    async def execute(self, stmt: Any) -> _FakeResult:
        self.executed_stmts.append(stmt)
        if not self._queue:
            return _FakeResult()
        return self._queue.pop(0)

    def add(self, obj: Any) -> None:
        if hasattr(obj, "id") and getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        now = datetime.now(UTC)
        if hasattr(obj, "created_at") and getattr(obj, "created_at", None) is None:
            obj.created_at = now
        if hasattr(obj, "updated_at") and getattr(obj, "updated_at", None) is None:
            obj.updated_at = now
        self.added.append(obj)

    async def delete(self, obj: Any) -> None:
        self.deleted.append(obj)

    async def flush(self) -> None:
        self.flush_count += 1

    async def commit(self) -> None:
        self.commit_count += 1


def _compile_pg_sql(stmt: Any) -> str:
    """将 SQLAlchemy 语句编译为 PostgreSQL 方言 SQL 文本以便断言过滤条件一致。"""
    return str(stmt.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))


def _make_admin(
    username: str,
    *,
    is_super_admin: bool = False,
    perm_codes: list[str] | None = None,
) -> AdminUser:
    now = datetime.now(UTC)
    perms = [
        AdminPermission(
            code=code, name=code, resource_type="api", route_path="", sort_order=0, status="active"
        )
        for code in (perm_codes or [])
    ]
    for p in perms:
        p.id = uuid.uuid4()
    roles: list[AdminRole] = []
    if perms:
        role = AdminRole(
            code=f"role_{username}", name=username, description="",
            is_system=False, status="active", permissions=perms,
        )
        role.id = uuid.uuid4()
        role.created_at = now
        role.updated_at = now
        roles.append(role)
    admin = AdminUser(
        username=username, email=f"{username}@spikeai.example",
        hashed_password="$2b$12$placeholder", display_name=username, avatar_url="",
        department_id=None, is_super_admin=is_super_admin, status="active",
        token_version=1, roles=roles,
    )
    admin.id = uuid.uuid4()
    admin.department = None
    admin.created_at = now
    admin.updated_at = now
    return admin


def _audit_entries(db: _FakeAsyncSession) -> list[AuditLog]:
    return [obj for obj in db.added if isinstance(obj, AuditLog)]


def _build_ops_test_app(
    *,
    fake_db: _FakeAsyncSession,
    admin_user: AdminUser | None = None,
) -> FastAPI:
    """构建挂载全部管理后台运营切片路由的独立 ASGI 测试应用。"""
    test_app = FastAPI()
    test_app.add_middleware(RequestIDMiddleware)
    _register_exception_handlers(test_app)

    ops_router = APIRouter(prefix="/api/v1/admin")
    for sub in (
        dashboard_router,
        c_user_router,
        character_router,
        chat_ops_router,
        llm_router,
        tavern_router,
    ):
        ops_router.include_router(sub)
    test_app.include_router(ops_router)

    async def _override_db() -> AsyncIterator[_FakeAsyncSession]:
        yield fake_db

    test_app.dependency_overrides[get_async_db] = _override_db

    if admin_user is not None:
        async def _override_admin() -> AdminUser:
            return admin_user

        test_app.dependency_overrides[get_current_admin] = _override_admin

    return test_app


def _make_provider(
    *,
    name: str = "openai-primary",
    provider_type: str = "openai",
    base_url: str = "https://93.184.216.34/v1",
    raw_api_key: str = "provider-test-token-9876543210",
    allow_local_ollama: bool = False,
    is_active: bool = True,
) -> LLMProvider:
    now = datetime.now(UTC)
    prov = LLMProvider(
        name=name,
        provider_type=provider_type,
        base_url=base_url,
        encrypted_api_key=encrypt_secret(raw_api_key) if raw_api_key else "",
        api_key_masked=mask_secret(raw_api_key) if raw_api_key else "",
        custom_headers_json={"X-Trace": "ops-test"},
        timeout_seconds=15,
        allow_local_ollama=allow_local_ollama,
        is_active=is_active,
        priority=10,
        last_health_status="unknown",
        last_health_checked_at=None,
    )
    prov.id = uuid.uuid4()
    prov.created_at = now
    prov.updated_at = now
    return prov


def _make_model(prov: LLMProvider, *, model_key: str = "gpt-4o-mini") -> LLMModel:
    now = datetime.now(UTC)
    model = LLMModel(
        provider_id=prov.id,
        model_key=model_key,
        display_name="GPT-4o Mini",
        tier="standard",
        currency="star",
        cost_per_turn=10,
        input_price_per_1k=1,
        output_price_per_1k=2,
        context_window=32768,
        max_output_tokens=2048,
        supports_reasoning=True,
        supports_embedding=False,
        is_enabled=True,
        is_public=True,
        default_preset_id=None,
        sort_order=10,
    )
    model.id = uuid.uuid4()
    model.provider = prov
    model.created_at = now
    model.updated_at = now
    return model


# ---------------------------------------------------------------------------
# 一、动态 RBAC 权限守卫 (403) 与双端 JWT 隔离 (401)
# ---------------------------------------------------------------------------


async def test_rbac_insufficient_permission_returns_403_across_ops_endpoints() -> None:
    """无对应权限码的普通管理员访问所有运营端点必须返回 HTTP 403。"""
    guest_admin = _make_admin("ops_guest", is_super_admin=False, perm_codes=[])
    test_app = _build_ops_test_app(fake_db=_FakeAsyncSession(), admin_user=guest_admin)
    rid = uuid.uuid4()

    requests = [
        ("GET", "/api/v1/admin/dashboard/overview", None),
        ("GET", "/api/v1/admin/c-users", None),
        ("PATCH", f"/api/v1/admin/c-users/{rid}/status", {"status": "disabled", "reason": "x"}),
        ("GET", "/api/v1/admin/characters", None),
        (
            "POST",
            f"/api/v1/admin/characters/{rid}/review",
            {"action": "approve", "review_note": "ok"},
        ),
        ("GET", "/api/v1/admin/chats/sessions", None),
        ("GET", "/api/v1/admin/llm/providers", None),
        (
            "POST",
            "/api/v1/admin/llm/providers",
            {
                "name": "p1",
                "provider_type": "openai",
                "base_url": "https://93.184.216.34/v1",
            },
        ),
        ("GET", "/api/v1/admin/tavern/presets", None),
        (
            "POST",
            "/api/v1/admin/tavern/regex/sandbox",
            {"pattern": "abc", "replacement": "def", "sample_text": "abc"},
        ),
    ]

    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://testserver"
    ) as client:
        for method, path, body in requests:
            resp = await client.request(method, path, json=body)
            assert resp.status_code == 403, f"Expected 403 for {method} {path}"
            assert resp.json()["code"] == int(ErrorCode.FORBIDDEN)


async def test_rbac_read_only_admin_cannot_perform_write_actions() -> None:
    """仅具只读权限码的管理员调用审核与用户写端点必须返回 HTTP 403。"""
    reader = _make_admin(
        "ops_reader",
        perm_codes=["admin:character:read", "admin:user:read", "admin:tavern:read"],
    )
    test_app = _build_ops_test_app(fake_db=_FakeAsyncSession(), admin_user=reader)
    rid = uuid.uuid4()

    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://testserver"
    ) as client:
        r_review = await client.post(
            f"/api/v1/admin/characters/{rid}/review",
            json={"action": "ban", "review_note": "越权尝试"},
        )
        r_user = await client.patch(
            f"/api/v1/admin/c-users/{rid}/status",
            json={"status": "disabled", "reason": "越权尝试"},
        )
        r_preset = await client.post(
            "/api/v1/admin/tavern/presets",
            json={"name": "越权预设"},
        )

    for resp in (r_review, r_user, r_preset):
        assert resp.status_code == 403
        assert resp.json()["code"] == int(ErrorCode.FORBIDDEN)


async def test_client_jwt_accessing_admin_endpoints_returns_401() -> None:
    """C 端签发的 JWT (aud=spikeai:client) 访问任何管理后台端点必被 401 拦截。"""
    client_token, _jti, _exp = create_client_access_token(uuid.uuid4(), token_version=1)
    test_app = _build_ops_test_app(fake_db=_FakeAsyncSession(), admin_user=None)

    endpoints = [
        "/api/v1/admin/dashboard/overview",
        "/api/v1/admin/c-users",
        "/api/v1/admin/characters",
        "/api/v1/admin/chats/sessions",
        "/api/v1/admin/llm/providers",
        "/api/v1/admin/tavern/presets",
    ]

    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://testserver"
    ) as client:
        for path in endpoints:
            resp = await client.get(path, headers={"Authorization": f"Bearer {client_token}"})
            assert resp.status_code == 401, f"Expected 401 for {path}, got {resp.status_code}"
            assert resp.json()["code"] == int(ErrorCode.UNAUTHORIZED)

        no_auth = await client.get("/api/v1/admin/dashboard/overview")
        assert no_auth.status_code == 401


# ---------------------------------------------------------------------------
# 二、运营仪表盘实时聚合与 C 端用户治理
# ---------------------------------------------------------------------------


async def test_dashboard_overview_aggregates_metrics_and_7d_trend() -> None:
    """仪表盘总览端点汇总实时 SQL 指标并按 UTC 日期升序补齐 7 日趋势点。"""
    today = datetime.now(UTC).date()
    yesterday = today - timedelta(days=1)
    db = _FakeAsyncSession([
        _FakeResult(one_row=(120, 5)),
        _FakeResult(rows=[("published", 30), ("draft", 4), ("banned", 2)]),
        _FakeResult(scalar=88),
        _FakeResult(scalar=1024),
        _FakeResult(one_row=(50000, 1200)),
        _FakeResult(scalar=3),
        _FakeResult(scalar=9),
        _FakeResult(rows=[(today, 5)]),
        _FakeResult(rows=[(yesterday, 42), (today, 18)]),
        _FakeResult(rows=[(today, "star", 300), (today, "moon", 15)]),
    ])
    admin = _make_admin("dash_viewer", perm_codes=["admin:dashboard:read"])
    test_app = _build_ops_test_app(fake_db=db, admin_user=admin)

    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://testserver"
    ) as client:
        resp = await client.get("/api/v1/admin/dashboard/overview")

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total_users"] == 120
    assert data["today_new_users"] == 5
    assert data["published_characters"] == 30
    assert data["draft_characters"] == 4
    assert data["banned_characters"] == 2
    assert data["total_chat_sessions"] == 88
    assert data["total_chat_messages"] == 1024
    assert data["total_star_coins_circulation"] == 50000
    assert data["total_moon_gems_circulation"] == 1200
    assert data["active_llm_providers"] == 3
    assert data["enabled_llm_models"] == 9
    assert len(data["trend_7d"]) == 7
    assert data["trend_7d"][-1]["day"] == today.isoformat()
    assert data["trend_7d"][-1]["star_volume"] == 300
    assert data["trend_7d"][-1]["moon_volume"] == 15
    assert data["trend_7d"][-2]["chat_messages"] == 42


async def test_c_user_disable_increments_token_version_revokes_refresh_and_audits() -> None:
    """禁用 C 端用户必递增 token_version、批量吊销 C 端刷新令牌并同事务落盘审计日志。"""
    now = datetime.now(UTC)
    target = User(
        email="player@example.com",
        hashed_password="hash",
        status="active",
        token_version=2,
        invite_code="INV12345",
    )
    target.id = uuid.uuid4()
    target.created_at = now
    target.updated_at = now

    db = _FakeAsyncSession([_FakeResult(scalar=target), _FakeResult()])
    operator = _make_admin("user_ops", perm_codes=["admin:user:write"])
    test_app = _build_ops_test_app(fake_db=db, admin_user=operator)

    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://testserver"
    ) as client:
        resp = await client.patch(
            f"/api/v1/admin/c-users/{target.id}/status",
            json={"status": "disabled", "reason": "异常高频滥用"},
        )

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["previous_status"] == "active"
    assert data["status"] == "disabled"
    assert data["token_version"] == 3
    assert data["sessions_revoked"] is True
    assert target.token_version == 3
    assert db.commit_count == 1

    # 验证吊销 SQL 精准作用于 refresh_tokens 表的 spikeai:client 受众
    revoke_sql = _compile_pg_sql(db.executed_stmts[1])
    assert "UPDATE refresh_tokens" in revoke_sql
    assert "spikeai:client" in revoke_sql

    audits = _audit_entries(db)
    assert len(audits) == 1
    assert audits[0].action == "admin:user:status_update"
    assert audits[0].resource_id == str(target.id)
    assert audits[0].detail_json["previous_status"] == "active"
    assert audits[0].detail_json["new_status"] == "disabled"
    assert audits[0].detail_json["token_version"] == "[REDACTED]"
    assert audits[0].detail_json["sessions_revoked"] is True
    assert audits[0].detail_json["reason"] == "异常高频滥用"


# ---------------------------------------------------------------------------
# 三、角色卡筛选过滤一致性与审核状态机
# ---------------------------------------------------------------------------


async def test_list_characters_keyword_filter_shared_by_count_and_list_queries() -> None:
    """角色卡 keyword 及多维筛选时 count 查询与列表查询必须共享完全一致的 WHERE 条件。"""
    now = datetime.now(UTC)
    creator_id = uuid.uuid4()
    ch = Character(
        creator_id=creator_id,
        name="星澜_100%",
        tagline="赛博歌姬",
        category="scifi",
        avatar_url="/api/v1/media/c1.png",
        tags=["赛博", "音乐"],
        spec_version="v3",
        is_nsfw=False,
        status="draft",
        review_note="",
    )
    ch.id = uuid.uuid4()
    ch.created_at = now
    ch.updated_at = now
    met = CharacterMetrics(
        character_id=ch.id,
        chat_count=12,
        message_count=96,
        like_count=7,
        favorite_count=3,
        hot_score=42.5,
    )

    db = _FakeAsyncSession([
        _FakeResult(scalar=1),
        _FakeResult(rows=[(ch, met, "creator@example.com", "创作者甲")]),
    ])
    page_data = await admin_content_service.list_characters(
        db,  # type: ignore[arg-type]
        keyword="星澜_100%",
        status="draft",
        category="scifi",
        is_nsfw=False,
        creator_id=creator_id,
        page=1,
        page_size=20,
    )

    assert page_data.total == 1
    assert len(page_data.items) == 1
    assert page_data.items[0].name == "星澜_100%"
    assert page_data.items[0].chat_count == 12

    count_sql = _compile_pg_sql(db.executed_stmts[0])
    list_sql = _compile_pg_sql(db.executed_stmts[1])
    count_where = count_sql.split("WHERE ", 1)[1]
    list_where = list_sql.split("WHERE ", 1)[1].split(" ORDER BY ", 1)[0]
    assert count_where == list_where
    bound_values = list(db.executed_stmts[0].compile(dialect=postgresql.dialect()).params.values())
    assert r"%星澜\_100\%%" in bound_values


async def test_review_character_approve_ban_restore_draft_updates_state_and_audits() -> None:
    """角色卡审核 approve / ban / restore_draft 必须准确流转状态并各自落盘审计日志。"""
    now = datetime.now(UTC)
    ch = Character(
        creator_id=uuid.uuid4(),
        name="银月守望者",
        category="fantasy",
        spec_version="v3",
        is_nsfw=False,
        status="draft",
        review_note="",
        published_at=None,
    )
    ch.id = uuid.uuid4()
    ch.created_at = now
    ch.updated_at = now

    reviewer = _make_admin("char_reviewer", perm_codes=["admin:character:review"])
    transitions = [
        ("approve", "draft", "published", "内容合规, 通过上架"),
        ("ban", "published", "banned", "涉嫌违规, 下架封禁"),
        ("restore_draft", "banned", "draft", "申诉通过, 退回草稿修改"),
    ]

    for action, exp_prev, exp_next, note in transitions:
        db = _FakeAsyncSession([_FakeResult(scalar=ch)])
        test_app = _build_ops_test_app(fake_db=db, admin_user=reviewer)
        async with httpx.AsyncClient(
            transport=ASGITransport(app=test_app), base_url="http://testserver"
        ) as client:
            resp = await client.post(
                f"/api/v1/admin/characters/{ch.id}/review",
                json={"action": action, "review_note": note},
            )

        assert resp.status_code == 200
        body = resp.json()["data"]
        assert body["previous_status"] == exp_prev
        assert body["status"] == exp_next
        assert body["review_note"] == note
        if action == "approve":
            assert body["published_at"] is not None
        assert db.commit_count == 1

        audits = _audit_entries(db)
        assert len(audits) == 1
        assert audits[0].action == "admin:character:review"
        assert audits[0].detail_json["review_action"] == action
        assert audits[0].detail_json["new_status"] == exp_next
        assert audits[0].detail_json["review_note"] == note


# ---------------------------------------------------------------------------
# 四、分支感知对话只读运维
# ---------------------------------------------------------------------------


def test_chat_ops_router_is_strictly_read_only() -> None:
    """对话运维路由严禁暴露任何修改或删除用户消息的写方法。"""
    methods: set[str] = set()
    for route in chat_ops_router.routes:
        route_methods = getattr(route, "methods", None)
        if route_methods:
            methods.update(route_methods)
    assert methods == {"GET"}


async def test_get_chat_transcript_returns_correct_branch_and_ordered_messages() -> None:
    """分支感知对话记录查看器按 DAG 父指针准确返回目标分支有序消息与计费汇总。"""
    now = datetime.now(UTC)
    sess_id = uuid.uuid4()
    user_id = uuid.uuid4()
    char_id = uuid.uuid4()
    b_main_id = uuid.uuid4()
    b_alt_id = uuid.uuid4()

    def _msg(
        branch_id: uuid.UUID,
        parent_id: uuid.UUID | None,
        role: str,
        content: str,
        offset_s: int,
        *,
        in_tok: int = 0,
        out_tok: int = 0,
        currency: str = "star",
        charged: int = 0,
    ) -> ChatMessage:
        m = ChatMessage(
            session_id=sess_id,
            branch_id=branch_id,
            parent_message_id=parent_id,
            role=role,
            content=content,
            thinking_content="",
            status="completed",
            finish_reason="stop",
            model_key="gpt-4o-mini",
            input_tokens=in_tok,
            output_tokens=out_tok,
            charged_currency=currency,
            charged_amount=charged,
            run_id=f"run-{offset_s}",
            context_trace_json={"hit_worldbooks": 1},
            is_deleted=False,
        )
        m.id = uuid.uuid4()
        m.created_at = now + timedelta(seconds=offset_s)
        m.updated_at = m.created_at
        return m

    m1 = _msg(b_main_id, None, "user", "你好, 进入主线", 1)
    m2 = _msg(b_main_id, m1.id, "assistant", "主线回复 1", 2, in_tok=10, out_tok=20, charged=5)
    m3 = _msg(b_main_id, m2.id, "user", "主线分支继续", 3)
    m4 = _msg(b_main_id, m3.id, "assistant", "主线结局", 4, in_tok=30, out_tok=40, charged=8)
    m5 = _msg(b_alt_id, m2.id, "user", "从 m2 分叉进入支线", 5)
    m6 = _msg(
        b_alt_id, m5.id, "assistant", "支线隐藏结局", 6,
        in_tok=50, out_tok=60, currency="moon", charged=2,
    )

    b_main = StoryBranch(
        session_id=sess_id, name="主线剧情", parent_branch_id=None,
        fork_message_id=None, head_message_id=m4.id, is_default=True, status="active",
    )
    b_main.id = b_main_id
    b_main.created_at = now
    b_main.updated_at = now

    b_alt = StoryBranch(
        session_id=sess_id, name="暗线分叉", parent_branch_id=b_main_id,
        fork_message_id=m2.id, head_message_id=m6.id, is_default=False, status="active",
    )
    b_alt.id = b_alt_id
    b_alt.created_at = now + timedelta(seconds=4)
    b_alt.updated_at = b_alt.created_at

    sess = ChatSession(
        user_id=user_id, character_id=char_id, title="星城夜话",
        active_branch_id=b_alt_id, is_pinned=False, is_archived=False,
    )
    sess.id = sess_id
    sess.created_at = now
    sess.updated_at = now

    # 1. 不传 branch_id 默认命中 active_branch_id (b_alt)
    db_active = _FakeAsyncSession([
        _FakeResult(one_row=(sess, "u@example.com", "旅人", "星澜")),
        _FakeResult(scalars=[b_main, b_alt]),
        _FakeResult(scalars=[m1, m2, m3, m4, m5, m6]),
    ])
    auditor = _make_admin("chat_auditor", perm_codes=["admin:chat:read"])
    test_app = _build_ops_test_app(fake_db=db_active, admin_user=auditor)

    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://testserver"
    ) as client:
        resp = await client.get(f"/api/v1/admin/chats/sessions/{sess_id}/transcript")

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["selected_branch_id"] == str(b_alt_id)
    assert [m["id"] for m in data["messages"]] == [str(m1.id), str(m2.id), str(m5.id), str(m6.id)]
    assert data["total_input_tokens"] == 60
    assert data["total_output_tokens"] == 80
    assert data["total_charged_star"] == 5
    assert data["total_charged_moon"] == 2

    # 2. 显式切换至主线分支 b_main
    db_main = _FakeAsyncSession([
        _FakeResult(one_row=(sess, "u@example.com", "旅人", "星澜")),
        _FakeResult(scalars=[b_main, b_alt]),
        _FakeResult(scalars=[m1, m2, m3, m4, m5, m6]),
    ])
    test_app_main = _build_ops_test_app(fake_db=db_main, admin_user=auditor)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app_main), base_url="http://testserver"
    ) as client:
        resp_main = await client.get(
            f"/api/v1/admin/chats/sessions/{sess_id}/transcript",
            params={"branch_id": str(b_main_id)},
        )

    assert resp_main.status_code == 200
    main_data = resp_main.json()["data"]
    assert main_data["selected_branch_id"] == str(b_main_id)
    assert [m["id"] for m in main_data["messages"]] == [
        str(m1.id), str(m2.id), str(m3.id), str(m4.id),
    ]
    assert main_data["total_charged_star"] == 13
    assert main_data["total_charged_moon"] == 0


# ---------------------------------------------------------------------------
# 五、LLM 渠道 SSRF 防护、MultiFernet 加密/轮换、安全探活与沙箱测试
# ---------------------------------------------------------------------------


async def test_llm_provider_create_and_update_block_ssrf_with_403() -> None:
    """渠道创建与更新传入私网/回环/云元数据地址时必被 network_guard 拦截返回 HTTP 403。"""
    operator = _make_admin("llm_ops", perm_codes=["admin:llm:write"])
    blocked_cases = [
        ("openai", "http://127.0.0.1:8080/v1", False),
        ("openai", "http://169.254.169.254/latest/meta-data", False),
        ("openai", "http://10.0.0.8/v1", False),
        ("openai", "http://127.0.0.1:11434", True),
    ]
    for idx, (ptype, url, allow_local) in enumerate(blocked_cases):
        db = _FakeAsyncSession([_FakeResult(scalar=None)])
        test_app = _build_ops_test_app(fake_db=db, admin_user=operator)
        async with httpx.AsyncClient(
            transport=ASGITransport(app=test_app), base_url="http://testserver"
        ) as client:
            resp = await client.post(
                "/api/v1/admin/llm/providers",
                json={
                    "name": f"ssrf-test-{idx}",
                    "provider_type": ptype,
                    "base_url": url,
                    "api_key": "sk-test-secret-0001",
                    "allow_local_ollama": allow_local,
                },
            )
        assert resp.status_code == 403, f"SSRF not blocked for {ptype} {url}"
        assert resp.json()["code"] == int(ErrorCode.FORBIDDEN)
        assert db.commit_count == 0

    # 更新渠道时试图篡改为内网地址同样返回 403
    existing = _make_provider()
    db_upd = _FakeAsyncSession([_FakeResult(scalar=existing)])
    test_app_upd = _build_ops_test_app(fake_db=db_upd, admin_user=operator)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app_upd), base_url="http://testserver"
    ) as client:
        resp_upd = await client.put(
            f"/api/v1/admin/llm/providers/{existing.id}",
            json={"base_url": "http://192.168.1.25/v1"},
        )
    assert resp_upd.status_code == 403
    assert resp_upd.json()["code"] == int(ErrorCode.FORBIDDEN)


async def test_llm_provider_encrypts_secret_and_only_exposes_masked_key() -> None:
    """渠道 API Key 经 MultiFernet 加密落库, 接口与审计日志绝不回显明文或密文。"""
    raw_secret = "provider-test-key-9876543210"
    db = _FakeAsyncSession([_FakeResult(scalar=None)])
    operator = _make_admin("llm_ops", perm_codes=["admin:llm:write"])
    test_app = _build_ops_test_app(fake_db=db, admin_user=operator)

    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://testserver"
    ) as client:
        resp = await client.post(
            "/api/v1/admin/llm/providers",
            json={
                "name": "openai-prod",
                "provider_type": "openai",
                "base_url": "https://93.184.216.34/v1",
                "api_key": raw_secret,
            },
        )

    assert resp.status_code == 201
    raw_body = resp.text
    data = resp.json()["data"]
    assert data["has_api_key"] is True
    assert data["api_key_masked"] == mask_secret(raw_secret)
    assert "encrypted_api_key" not in data
    assert "api_key" not in data
    assert raw_secret not in raw_body

    providers_added = [obj for obj in db.added if isinstance(obj, LLMProvider)]
    assert len(providers_added) == 1
    stored = providers_added[0]
    assert stored.encrypted_api_key != raw_secret
    assert stored.encrypted_api_key not in raw_body
    assert decrypt_secret(stored.encrypted_api_key) == raw_secret

    audits = _audit_entries(db)
    assert len(audits) == 1
    audit_text = json.dumps(audits[0].detail_json, ensure_ascii=False)
    assert raw_secret not in audit_text
    assert stored.encrypted_api_key not in audit_text


async def test_llm_provider_rotate_keys_reencrypts_zero_downtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """rotate-keys 使用 MultiFernet 将旧密钥密文无停机重加密至新首密钥并写审计。"""
    k_old = Fernet.generate_key().decode("ascii")
    k_new = Fernet.generate_key().decode("ascii")
    secret_plain = "provider-rotate-zero-downtime-8888"

    # 先以旧密钥加密渠道 A, 渠道 B 无密钥用于验证 skipped_count
    monkeypatch.setenv("SPIKEAI_FERNET_KEYS", k_old)
    get_settings.cache_clear()
    crypto_mod._build_multi_fernet.cache_clear()
    try:
        prov_a = _make_provider(name="prov-a", raw_api_key=secret_plain)
        prov_b = _make_provider(name="prov-b", raw_api_key="")
        old_cipher = prov_a.encrypted_api_key

        # 上线新密钥为首密钥、旧密钥为次密钥执行零停机轮换
        monkeypatch.setenv("SPIKEAI_FERNET_KEYS", f"{k_new},{k_old}")
        get_settings.cache_clear()
        crypto_mod._build_multi_fernet.cache_clear()

        db = _FakeAsyncSession([_FakeResult(scalars=[prov_a, prov_b])])
        operator = _make_admin("llm_rotator", perm_codes=["admin:llm:write"])
        test_app = _build_ops_test_app(fake_db=db, admin_user=operator)

        async with httpx.AsyncClient(
            transport=ASGITransport(app=test_app), base_url="http://testserver"
        ) as client:
            resp = await client.post("/api/v1/admin/llm/providers/rotate-keys")

        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["total_providers"] == 2
        assert data["rotated_count"] == 1
        assert data["skipped_count"] == 1
        assert prov_a.encrypted_api_key != old_cipher
        assert Fernet(k_new.encode("ascii")).decrypt(
            prov_a.encrypted_api_key.encode("ascii")
        ).decode("utf-8") == secret_plain
        assert prov_b.encrypted_api_key == ""
        assert _audit_entries(db)[0].action == "admin:llm:provider:rotate_keys"
    finally:
        get_settings.cache_clear()
        crypto_mod._build_multi_fernet.cache_clear()


async def test_llm_probe_uses_only_db_base_url_and_blocks_ssrf_redirect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """探活仅向数据库既有基址发起请求, 忽略外部覆写载荷并拦截 3xx 内网重定向。"""
    raw_secret = "provider-probe-only-db-target"
    prov = _make_provider(base_url="https://93.184.216.34/v1", raw_api_key=raw_secret)
    seen_requests: list[httpx.Request] = []

    def _ok_handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        return httpx.Response(200, json={"data": [{"id": "gpt-4o-mini"}]})

    monkeypatch.setattr(
        admin_llm_service,
        "_safe_http_client",
        lambda timeout, allow_local: httpx.AsyncClient(
            transport=httpx.MockTransport(_ok_handler),
            timeout=httpx.Timeout(timeout),
            follow_redirects=True,
            event_hooks={"response": [build_safe_redirect_hook(allow_local_ollama=allow_local)]},
        ),
    )

    operator = _make_admin("llm_prober", perm_codes=["admin:llm:write"])
    db_ok = _FakeAsyncSession([_FakeResult(scalar=prov)])
    test_app_ok = _build_ops_test_app(fake_db=db_ok, admin_user=operator)

    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app_ok), base_url="http://testserver"
    ) as client:
        # 即使调用方附带伪造 base_url 请求体, 路由与服务层仍严格仅使用库中既有地址
        resp = await client.post(
            f"/api/v1/admin/llm/providers/{prov.id}/probe",
            json={"base_url": "https://attacker.example/steal"},
        )

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["health_status"] == "healthy"
    assert data["http_status"] == 200
    assert prov.last_health_status == "healthy"
    assert len(seen_requests) == 1
    assert str(seen_requests[0].url) == "https://93.184.216.34/v1/models"
    assert seen_requests[0].headers["authorization"] == f"Bearer {raw_secret}"

    # 验证 302 跳转至云元数据地址被 SSRF 重定向钩子拦截返回 403 并写入 denied 审计
    def _redirect_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            302, headers={"Location": "http://169.254.169.254/latest/meta-data/"}
        )

    monkeypatch.setattr(
        admin_llm_service,
        "_safe_http_client",
        lambda timeout, allow_local: httpx.AsyncClient(
            transport=httpx.MockTransport(_redirect_handler),
            timeout=httpx.Timeout(timeout),
            follow_redirects=True,
            event_hooks={"response": [build_safe_redirect_hook(allow_local_ollama=allow_local)]},
        ),
    )

    db_redir = _FakeAsyncSession([_FakeResult(scalar=prov)])
    test_app_redir = _build_ops_test_app(fake_db=db_redir, admin_user=operator)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app_redir), base_url="http://testserver"
    ) as client:
        resp_redir = await client.post(f"/api/v1/admin/llm/providers/{prov.id}/probe")

    assert resp_redir.status_code == 403
    assert prov.last_health_status == "down"
    assert _audit_entries(db_redir)[0].status == "denied"


async def test_llm_sandbox_chat_returns_reply_tokens_and_latency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """模型单轮对话沙箱解密凭据调用上游并返回正文、思考链、Token 统计与耗时。"""
    raw_secret = "provider-sandbox-test-token-123456"
    prov = _make_provider(base_url="https://93.184.216.34/v1", raw_api_key=raw_secret)
    model = _make_model(prov, model_key="deepseek-r1-demo")
    captured: dict[str, Any] = {}

    def _sandbox_handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "你好, 这是真实沙箱返回内容。",
                            "reasoning_content": "先思考再回答",
                        },
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 42, "completion_tokens": 18},
            },
        )

    monkeypatch.setattr(
        admin_llm_service,
        "_safe_http_client",
        lambda timeout, allow_local: httpx.AsyncClient(
            transport=httpx.MockTransport(_sandbox_handler),
            timeout=httpx.Timeout(timeout),
            follow_redirects=True,
            event_hooks={"response": [build_safe_redirect_hook(allow_local_ollama=allow_local)]},
        ),
    )

    db = _FakeAsyncSession([_FakeResult(scalar=model)])
    operator = _make_admin("llm_tester", perm_codes=["admin:llm:write"])
    test_app = _build_ops_test_app(fake_db=db, admin_user=operator)

    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://testserver"
    ) as client:
        resp = await client.post(
            "/api/v1/admin/llm/sandbox/chat",
            json={
                "model_id": str(model.id),
                "prompt": "打个招呼",
                "system_prompt": "简短回答",
                "temperature": 0.5,
                "max_tokens": 256,
            },
        )

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["reply"] == "你好, 这是真实沙箱返回内容。"
    assert data["reasoning"] == "先思考再回答"
    assert data["finish_reason"] == "stop"
    assert data["input_tokens"] == 42
    assert data["output_tokens"] == 18
    assert data["total_tokens"] == 60
    assert isinstance(data["latency_ms"], int) and data["latency_ms"] >= 0
    assert captured["url"] == "https://93.184.216.34/v1/chat/completions"
    assert captured["auth"] == f"Bearer {raw_secret}"
    assert captured["body"]["model"] == "deepseek-r1-demo"
    assert _audit_entries(db)[0].action == "admin:llm:sandbox:chat"


# ---------------------------------------------------------------------------
# 六、系统酒馆预设 CRUD 与 is_default 互斥、防 ReDoS 正则 0.2s 沙箱与世界书治理
# ---------------------------------------------------------------------------


async def test_system_preset_crud_and_is_default_mutual_exclusivity() -> None:
    """系统酒馆预设 CRUD 保证 is_default 互斥、更新递增 version 并落盘审计。"""
    operator = _make_admin("tavern_ops", perm_codes=["admin:tavern:write"])

    # 1. 创建默认系统预设 -> 先执行 UPDATE 清除其他系统默认标记
    db_create = _FakeAsyncSession([_FakeResult()])
    app_create = _build_ops_test_app(fake_db=db_create, admin_user=operator)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app_create), base_url="http://testserver"
    ) as client:
        r_create = await client.post(
            "/api/v1/admin/tavern/presets",
            json={
                "name": "叙梦默认文风",
                "is_default": True,
                "sampling_params_json": {"top_p": 0.9},
            },
        )

    assert r_create.status_code == 201
    created = r_create.json()["data"]
    assert created["scope"] == "system"
    assert created["is_default"] is True
    assert created["version"] == 1
    clear_sql = _compile_pg_sql(db_create.executed_stmts[0])
    assert "UPDATE tavern_presets SET is_default=false" in clear_sql
    assert "tavern_presets.scope = 'system'" in clear_sql
    assert _audit_entries(db_create)[0].action == "admin:tavern:preset:create"

    # 2. 更新系统预设为默认 -> 清除其他预设默认标记且 version 递增为 2
    preset = next(obj for obj in db_create.added if isinstance(obj, TavernPreset))
    preset.is_default = False
    db_upd = _FakeAsyncSession([_FakeResult(scalar=preset), _FakeResult()])
    app_upd = _build_ops_test_app(fake_db=db_upd, admin_user=operator)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app_upd), base_url="http://testserver"
    ) as client:
        r_upd = await client.put(
            f"/api/v1/admin/tavern/presets/{preset.id}",
            json={"name": "叙梦精选文风", "is_default": True},
        )

    assert r_upd.status_code == 200
    updated = r_upd.json()["data"]
    assert updated["name"] == "叙梦精选文风"
    assert updated["is_default"] is True
    assert updated["version"] == 2
    upd_clear_sql = _compile_pg_sql(db_upd.executed_stmts[1])
    assert "UPDATE tavern_presets SET is_default=false" in upd_clear_sql
    assert str(preset.id) in upd_clear_sql
    assert _audit_entries(db_upd)[0].action == "admin:tavern:preset:update"

    # 3. 删除系统预设
    db_del = _FakeAsyncSession([_FakeResult(scalar=preset)])
    app_del = _build_ops_test_app(fake_db=db_del, admin_user=operator)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app_del), base_url="http://testserver"
    ) as client:
        r_del = await client.delete(f"/api/v1/admin/tavern/presets/{preset.id}")

    assert r_del.status_code == 200
    assert r_del.json()["data"]["affected_id"] == str(preset.id)
    assert preset in db_del.deleted
    assert _audit_entries(db_del)[0].action == "admin:tavern:preset:delete"


async def test_regex_sandbox_blocks_redos_within_timeout_and_runs_safe_regex() -> None:
    """ReDoS 灾难性回溯正则必须在 0.2s 超时被安全拦截, 正常正则准确替换。"""
    operator = _make_admin("regex_ops", perm_codes=["admin:tavern:write"])
    test_app = _build_ops_test_app(fake_db=_FakeAsyncSession(), admin_user=operator)
    evil_sample = "a" * 45 + "!"

    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://testserver"
    ) as client:
        t0 = time.perf_counter()
        r_redos = await client.post(
            "/api/v1/admin/tavern/regex/sandbox",
            json={"pattern": r"(a|aa)+b", "replacement": "X", "sample_text": evil_sample},
        )
        wall_seconds = time.perf_counter() - t0

        r_ok = await client.post(
            "/api/v1/admin/tavern/regex/sandbox",
            json={
                "pattern": r"hello\s+(\w+)",
                "replacement": r"hi \1",
                "sample_text": "Hello World, HELLO Naro",
                "flags": ["i"],
            },
        )

        r_invalid = await client.post(
            "/api/v1/admin/tavern/regex/sandbox",
            json={"pattern": r"[unclosed", "replacement": "", "sample_text": "abc"},
        )

    assert r_redos.status_code == 200
    redos_data = r_redos.json()["data"]
    assert redos_data["timed_out"] is True
    assert redos_data["matched_count"] == 0
    assert redos_data["output_text"] == evil_sample
    assert "ReDoS" in redos_data["detail"]
    assert wall_seconds < 1.5

    assert r_ok.status_code == 200
    ok_data = r_ok.json()["data"]
    assert ok_data["timed_out"] is False
    assert ok_data["matched_count"] == 2
    assert ok_data["output_text"] == "hi World, hi Naro"

    assert r_invalid.status_code == 400
    assert r_invalid.json()["code"] == int(ErrorCode.BAD_REQUEST)


async def test_worldbook_visibility_update_increments_version_and_audits() -> None:
    """运营调整世界书公开状态必递增缓存版本号并写入审计日志。"""
    now = datetime.now(UTC)
    wb = WorldBook(
        owner_user_id=uuid.uuid4(),
        character_id=None,
        name="苍穹纪元设定集",
        description="公开世界书",
        is_public=True,
        scan_depth=6,
        token_budget=2048,
        recursive_scan=False,
        max_recursion_depth=2,
        version=2,
    )
    wb.id = uuid.uuid4()
    wb.created_at = now
    wb.updated_at = now

    db = _FakeAsyncSession([_FakeResult(scalar=wb)])
    operator = _make_admin("wb_ops", perm_codes=["admin:tavern:write"])
    test_app = _build_ops_test_app(fake_db=db, admin_user=operator)

    async with httpx.AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://testserver"
    ) as client:
        resp = await client.patch(
            f"/api/v1/admin/tavern/worldbooks/{wb.id}/visibility",
            json={"is_public": False, "reason": "合规下架"},
        )

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["previous_is_public"] is True
    assert data["is_public"] is False
    assert data["version"] == 3
    assert _audit_entries(db)[0].action == "admin:tavern:worldbook:visibility"
    assert db.commit_count == 1
