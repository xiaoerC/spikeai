"""社区榜单、创作者公开主页、题材专题与公开系统预设广场单元测试。

纯内存隔离异步数据库与零外部依赖 FastAPI 测试客户端, 覆盖:
- GET /api/v1/community/leaderboards: 匿名访问、热度榜/畅聊榜/创作者综合影响力榜排序、
  draft/banned 状态过滤、limit 截断以及 period=week / period=month 时间窗口过滤;
- GET /api/v1/community/creators/{creator_id}: 匿名访问资料与公开作品聚合 (过滤 draft/private)、
  登录用户关注后的实时 follower_count 与 is_following 变更以及不存在/已注销创作者 404;
- GET /api/v1/community/tags: 全站公开角色总数、题材分类计数与代表封面选取以及标签降序统计;
- GET /api/v1/community/presets: 仅返回启用态系统预设并按默认标记与更新时间排序,
  过滤停用与用户私有预设。
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport
from sqlalchemy.dialects import postgresql
from sqlalchemy.sql.elements import False_, Null, True_

from app.api.v1.character import router as character_router
from app.api.v1.community import router as community_router
from app.core.database import get_async_db
from app.core.rate_limit import clear_memory_buckets
from app.core.security import clear_memory_blacklist, create_client_access_token
from app.main import RequestIDMiddleware, _register_exception_handlers
from app.models.character import Character, CharacterFollow, CharacterMetrics
from app.models.tavern import TavernPreset
from app.models.user import User, UserProfile, UserWallet


@pytest.fixture(autouse=True)
def _isolate_offline_redis(monkeypatch: pytest.MonkeyPatch) -> None:
    """单元测试中离线隔离 Redis, 退回内存黑名单与限流桶。"""
    clear_memory_blacklist()
    clear_memory_buckets()

    def _raise_offline() -> Any:
        raise OSError("unit-test-offline-redis")

    monkeypatch.setattr("app.core.security.get_redis_client", _raise_offline)
    monkeypatch.setattr("app.core.rate_limit.get_redis_client", _raise_offline)


class _FakeScalarResult:
    """模拟 SQLAlchemy ScalarResult 集合读取接口。"""

    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)


class _FakeExecuteResult:
    """模拟 SQLAlchemy Result 标量、元组与集合读取接口。"""

    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalar_one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None

    def scalar_one(self) -> Any:
        assert self._rows, "期望查询至少返回一条标量结果"
        return self._rows[0]

    def all(self) -> list[Any]:
        return list(self._rows)

    def scalars(self) -> _FakeScalarResult:
        return _FakeScalarResult(self._rows)


def _extract_rhs_value(expr: Any) -> Any:
    """提取 SQLAlchemy 二元表达式右值。"""
    if isinstance(expr, Null):
        return None
    if isinstance(expr, True_):
        return True
    if isinstance(expr, False_):
        return False
    return getattr(expr, "value", expr)


def _eval_clause(obj: Any, expr: Any) -> bool:
    """递归求值 SQLAlchemy WHERE 过滤表达式。"""
    if expr is None:
        return True

    inner = getattr(expr, "element", None)
    op = getattr(expr, "operator", None)
    if inner is not None and op is not None:
        op_name = getattr(op, "__name__", str(op))
        if op_name in ("inv", "not_", "neg"):
            return not _eval_clause(obj, inner)
        return _eval_clause(obj, inner)
    if inner is not None and getattr(expr, "left", None) is None:
        return _eval_clause(obj, inner)

    clauses = getattr(expr, "clauses", None)
    if clauses is not None:
        op_name = getattr(op, "__name__", "and_") if op is not None else "and_"
        if op_name == "or_":
            return any(_eval_clause(obj, child) for child in clauses)
        return all(_eval_clause(obj, child) for child in clauses)

    left = getattr(expr, "left", None)
    right = getattr(expr, "right", None)
    if left is None or op is None:
        return True

    col_name = getattr(left, "name", str(left))
    op_name = getattr(op, "__name__", str(op))
    actual = getattr(obj, col_name, None)
    val = _extract_rhs_value(right)

    if op_name in ("eq", "is_"):
        return bool(actual == val)
    if op_name in ("ne", "is_not"):
        return bool(actual != val)
    if op_name == "in_op":
        return bool(actual in val)
    if op_name == "ge":
        return actual is not None and bool(actual >= val)
    if op_name == "gt":
        return actual is not None and bool(actual > val)
    if op_name == "le":
        return actual is not None and bool(actual <= val)
    if op_name == "lt":
        return actual is not None and bool(actual < val)
    return True


def _matches_where(obj: Any, stmt: Any) -> bool:
    """判断内存 ORM 实体是否满足 Select 语句的全部 WHERE 谓词。"""
    return all(_eval_clause(obj, criterion) for criterion in getattr(stmt, "_where_criteria", ()))


class InMemoryCommunityDB:
    """面向社区榜单、创作者主页、专题目录与系统预设查询的进程内异步数据库桩。"""

    def __init__(self) -> None:
        self.users: list[User] = []
        self.profiles: list[UserProfile] = []
        self.wallets: list[UserWallet] = []
        self.characters: list[Character] = []
        self.metrics: list[CharacterMetrics] = []
        self.follows: list[CharacterFollow] = []
        self.tavern_presets: list[TavernPreset] = []
        self.commit_count: int = 0
        self.flush_count: int = 0

    def _store_for(self, entity: type[Any]) -> list[Any]:
        mapping: dict[type[Any], list[Any]] = {
            User: self.users,
            UserProfile: self.profiles,
            UserWallet: self.wallets,
            Character: self.characters,
            CharacterMetrics: self.metrics,
            CharacterFollow: self.follows,
            TavernPreset: self.tavern_presets,
        }
        return mapping[entity]

    def add(self, instance: Any) -> None:
        store = self._store_for(type(instance))
        if instance not in store:
            store.append(instance)

    def add_all(self, instances: list[Any]) -> None:
        for item in instances:
            self.add(item)

    async def delete(self, instance: Any) -> None:
        store = self._store_for(type(instance))
        if instance in store:
            store.remove(instance)

    async def flush(self) -> None:
        self.flush_count += 1

    async def commit(self) -> None:
        self.commit_count += 1

    async def rollback(self) -> None:
        return None

    @staticmethod
    def _infer_entity(sql_text: str) -> type[Any]:
        table_map: tuple[tuple[str, type[Any]], ...] = (
            ("FROM character_follows", CharacterFollow),
            ("FROM character_metrics", CharacterMetrics),
            ("FROM characters", Character),
            ("FROM tavern_presets", TavernPreset),
            ("FROM user_wallets", UserWallet),
            ("FROM user_profiles", UserProfile),
            ("FROM users", User),
        )
        for marker, model in table_map:
            if marker in sql_text:
                return model
        raise AssertionError(f"无法从 SQL 推断实体表: {sql_text}")

    def _hydrate_relations(self, entity: type[Any], rows: list[Any]) -> None:
        """按需回填内存 ORM 对象关联属性。"""
        if entity is User:
            prof_map = {p.user_id: p for p in self.profiles}
            wallet_map = {w.user_id: w for w in self.wallets}
            for user in rows:
                if user.id in prof_map:
                    user.profile = prof_map[user.id]
                if user.id in wallet_map:
                    user.wallet = wallet_map[user.id]
        elif entity is Character:
            metrics_map = {m.character_id: m for m in self.metrics}
            for char in rows:
                char.metrics = metrics_map.get(char.id, char.metrics)

    def _sort_rows(self, entity: type[Any], rows: list[Any], sql_lower: str) -> list[Any]:
        """根据编译后 SQL 的 ORDER BY 子句执行内存排序。"""
        order_idx = sql_lower.rfind("order by ")
        order_part = sql_lower[order_idx:] if order_idx >= 0 else ""

        if entity is Character:
            if "character_metrics.hot_score" in order_part:
                return sorted(
                    rows,
                    key=lambda c: (c.metrics.hot_score if c.metrics else 0.0, c.created_at),
                    reverse=True,
                )
            if "character_metrics.chat_count" in order_part:
                return sorted(
                    rows,
                    key=lambda c: (
                        c.metrics.chat_count if c.metrics else 0,
                        c.metrics.message_count if c.metrics else 0,
                    ),
                    reverse=True,
                )
        elif entity is TavernPreset and "tavern_presets.is_default" in order_part:
            return sorted(
                rows,
                key=lambda p: (bool(p.is_default), p.updated_at),
                reverse=True,
            )
        return rows

    async def execute(self, stmt: Any) -> _FakeExecuteResult:
        compiled = stmt.compile(dialect=postgresql.dialect())  # type: ignore[no-untyped-call]
        sql_text = str(compiled)
        sql_lower = sql_text.lower()
        col_descs = list(getattr(stmt, "column_descriptions", ()))
        entity = col_descs[0].get("entity") if col_descs else None
        if entity is None:
            entity = self._infer_entity(sql_text)

        matched = [r for r in self._store_for(entity) if _matches_where(r, stmt)]
        self._hydrate_relations(entity, matched)

        # 1) 创作者粉丝分组聚合查询 (creator_id, count(id))
        if entity is CharacterFollow and "group by" in sql_lower and len(col_descs) == 2:
            counts: dict[uuid.UUID, int] = defaultdict(int)
            for row in matched:
                counts[row.creator_id] += 1
            return _FakeExecuteResult(list(counts.items()))

        # 2) 普通 COUNT(*) 标量查询
        if len(col_descs) == 1 and "count(" in sql_lower and "group by" not in sql_lower:
            return _FakeExecuteResult([len(matched)])

        # 3) 常规排序、分页与单列投影
        rows = self._sort_rows(entity, matched, sql_lower)
        offset_val = getattr(stmt, "_offset_clause", None)
        limit_val = getattr(stmt, "_limit_clause", None)
        start = int(getattr(offset_val, "value", 0) or 0)
        end = start + int(getattr(limit_val, "value", len(rows))) if limit_val is not None else None
        rows = rows[start:end]

        if len(col_descs) == 1 and col_descs[0].get("expr") is not None:
            col_name = getattr(col_descs[0]["expr"], "name", None)
            if isinstance(col_name, str) and hasattr(entity, col_name):
                rows = [getattr(r, col_name) for r in rows]

        return _FakeExecuteResult(rows)


def _seed_user(
    db: InMemoryCommunityDB,
    *,
    username: str,
    bio: str = "测试账号",
    avatar_url: str = "/api/v1/upload/files/avatars/demo.png",
    player_level: int = 1,
    creator_level: int = 1,
    status: str = "active",
    created_at: datetime | None = None,
) -> tuple[User, str]:
    """创建内存用户、资料、钱包并签发真实 C 端 JWT 访问令牌。"""
    ts = created_at or datetime.now(UTC)
    uid = uuid.uuid4()
    user = User(
        id=uid,
        email=f"{uid.hex[:8]}@spikeai.dev",
        hashed_password="hashed-demo-password",
        status=status,
        token_version=1,
        invite_code=uid.hex[:8].upper(),
        created_at=ts,
        updated_at=ts,
    )
    profile = UserProfile(
        user_id=uid,
        username=username,
        avatar_url=avatar_url,
        bio=bio,
        player_level=player_level,
        player_xp=max(0, (player_level - 1) * 1000),
        creator_level=creator_level,
        creator_xp=max(0, (creator_level - 1) * 1000),
        created_at=ts,
        updated_at=ts,
    )
    wallet = UserWallet(
        user_id=uid,
        star_coins=5000,
        moon_gems=200,
        version=0,
        created_at=ts,
        updated_at=ts,
    )
    user.profile = profile
    user.wallet = wallet
    db.add_all([user, profile, wallet])
    token, _jti, _exp = create_client_access_token(user.id, user.token_version)
    return user, token


def _seed_character(
    db: InMemoryCommunityDB,
    *,
    creator_id: uuid.UUID,
    name: str,
    category: str = "sci-fi",
    status: str = "published",
    avatar_url: str = "/api/v1/upload/files/avatars/poster.png",
    tags: list[str] | None = None,
    chat_count: int = 0,
    message_count: int = 0,
    like_count: int = 0,
    tip_total_coins: int = 0,
    hot_score: float = 0.0,
    created_at: datetime | None = None,
    updated_at: datetime | None = None,
) -> tuple[Character, CharacterMetrics]:
    """向内存库写入角色卡与配套指标行。"""
    now = datetime.now(UTC)
    c_ts = created_at or now
    u_ts = updated_at or c_ts
    cid = uuid.uuid4()
    char = Character(
        id=cid,
        creator_id=creator_id,
        name=name,
        tagline=f"{name} 副标题",
        category=category,
        avatar_url=avatar_url,
        banner_url="",
        description="角色背景人设描述文本",
        personality="冷静细腻",
        scenario="暗夜观测室",
        first_message="你好, 欢迎来到观测站。",
        alternate_greetings=[],
        example_dialogues="",
        system_prompt="保持沉浸叙事风格。",
        post_history_instructions="",
        creator_notes="",
        prologue_html="",
        tags=list(tags or []),
        extensions={},
        character_version="1.0.0",
        spec_version="v3",
        is_nsfw=False,
        status=status,
        review_note="",
        published_at=c_ts if status == "published" else None,
        source_card_sha256="",
        created_at=c_ts,
        updated_at=u_ts,
    )
    metrics = CharacterMetrics(
        character_id=cid,
        view_count=10,
        chat_count=chat_count,
        message_count=message_count,
        like_count=like_count,
        favorite_count=0,
        comment_count=0,
        rating_count=0,
        rating_sum=0,
        tip_total_coins=tip_total_coins,
        hot_score=hot_score,
        created_at=c_ts,
        updated_at=u_ts,
    )
    char.metrics = metrics
    db.add_all([char, metrics])
    return char, metrics


def _seed_follow(
    db: InMemoryCommunityDB,
    *,
    follower_id: uuid.UUID,
    creator_id: uuid.UUID,
) -> CharacterFollow:
    """写入创作者关注关系记录。"""
    follow = CharacterFollow(
        id=uuid.uuid4(),
        follower_id=follower_id,
        creator_id=creator_id,
        created_at=datetime.now(UTC),
    )
    db.add(follow)
    return follow


def _seed_preset(
    db: InMemoryCommunityDB,
    *,
    scope: str,
    name: str,
    owner_user_id: uuid.UUID | None = None,
    description: str = "",
    is_default: bool = False,
    is_active: bool = True,
    updated_at: datetime | None = None,
) -> TavernPreset:
    """向内存库写入酒馆预设实体。"""
    ts = updated_at or datetime.now(UTC)
    preset = TavernPreset(
        id=uuid.uuid4(),
        scope=scope,
        owner_user_id=owner_user_id,
        name=name,
        description=description,
        is_default=is_default,
        is_active=is_active,
        prompts_json=[
            {
                "identifier": "main",
                "name": "主系统指令",
                "role": "system",
                "content": "保持细腻沉浸式叙事。",
                "marker": False,
                "enabled": True,
            }
        ],
        prompt_order_json=[{"identifier": "main", "enabled": True}],
        sampling_params_json={"temperature": 0.85, "top_p": 0.92, "max_tokens": 2048},
        regex_scripts_json=[],
        formatting_json={
            "wi_format": "{0}",
            "scenario_format": "{{scenario}}",
            "personality_format": "{{personality}}",
            "trim_spaces": True,
        },
        version=1,
        created_at=ts,
        updated_at=ts,
    )
    db.add(preset)
    return preset


def _build_api_app(db: InMemoryCommunityDB) -> FastAPI:
    """挂载真实 community 与 character 路由及统一异常处理器, 仅注入内存数据库会话。"""
    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)
    _register_exception_handlers(app)
    app.include_router(community_router, prefix="/api/v1")
    app.include_router(character_router, prefix="/api/v1")

    async def _override_db() -> AsyncIterator[InMemoryCommunityDB]:
        yield db

    app.dependency_overrides[get_async_db] = _override_db
    return app


# ---------------------------------------------------------------------------
# 1. GET /api/v1/community/leaderboards 榜单排序、状态过滤与时间窗口
# ---------------------------------------------------------------------------


async def test_community_leaderboards_ranking_and_status_filter() -> None:
    """校验匿名可访问、热度/畅聊/创作者三榜降序排列且严格过滤 draft/banned 角色。"""
    db = InMemoryCommunityDB()
    now = datetime.now(UTC)

    creator_a, _ = _seed_user(db, username="林汐工作室", bio="深空叙事工坊", creator_level=6)
    creator_b, _ = _seed_user(db, username="星海织梦社", bio="古典悬疑厂牌", creator_level=4)
    creator_c, _ = _seed_user(db, username="雾港剧社", bio="推理短篇集", creator_level=3)
    creator_hidden, _ = _seed_user(db, username="仅草稿作者", creator_level=2)
    fan_1, _ = _seed_user(db, username="观察者甲")
    fan_2, _ = _seed_user(db, username="观察者乙")

    # 创作者 A: 2 张公开卡 (hot_score 合计 250.0, chat 合计 55, tips 合计 400) + 1 粉丝
    c_a1, _ = _seed_character(
        db,
        creator_id=creator_a.id,
        name="星海引路人",
        hot_score=180.0,
        chat_count=40,
        message_count=100,
        tip_total_coins=300,
        created_at=now - timedelta(hours=3),
    )
    c_a2, _ = _seed_character(
        db,
        creator_id=creator_a.id,
        name="白昼档案",
        hot_score=70.0,
        chat_count=15,
        message_count=50,
        tip_total_coins=100,
        created_at=now - timedelta(hours=4),
    )
    # 创作者 A 名下的 draft 与 banned 卡即便指标极高也必须被彻底过滤
    _seed_character(
        db,
        creator_id=creator_a.id,
        name="未公开草稿卡",
        status="draft",
        hot_score=9999.0,
        chat_count=9999,
        message_count=9999,
        tip_total_coins=9999,
    )
    _seed_character(
        db,
        creator_id=creator_a.id,
        name="已封禁违规卡",
        status="banned",
        hot_score=8888.0,
        chat_count=8888,
        message_count=8888,
        tip_total_coins=8888,
    )
    _seed_follow(db, follower_id=fan_1.id, creator_id=creator_a.id)

    # 创作者 B 与 C 热度总和均为 120.0, 畅聊数均为 300; B 消息数与粉丝数更高应排在 C 前
    c_b1, _ = _seed_character(
        db,
        creator_id=creator_b.id,
        name="长夜酒馆",
        hot_score=120.0,
        chat_count=300,
        message_count=800,
        tip_total_coins=500,
        created_at=now - timedelta(hours=1),
    )
    _seed_follow(db, follower_id=fan_1.id, creator_id=creator_b.id)
    _seed_follow(db, follower_id=fan_2.id, creator_id=creator_b.id)

    c_c1, _ = _seed_character(
        db,
        creator_id=creator_c.id,
        name="雾港谜案",
        hot_score=120.0,
        chat_count=300,
        message_count=150,
        tip_total_coins=50,
        created_at=now - timedelta(hours=2),
    )

    # 创作者 D 仅有 draft 与 banned 角色, 不应进入创作者榜
    _seed_character(
        db, creator_id=creator_hidden.id, name="草稿独占", status="draft", hot_score=5000.0
    )
    _seed_character(
        db, creator_id=creator_hidden.id, name="封禁独占", status="banned", hot_score=6000.0
    )

    app = _build_api_app(db)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        resp = await client.get("/api/v1/community/leaderboards")
        resp_limited = await client.get("/api/v1/community/leaderboards", params={"limit": 2})

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["period"] == "all"
    assert data["generated_at"]

    # hot_characters 按 hot_score 降序 (同分按 created_at 降序), 不含 draft/banned
    hot_ids = [item["id"] for item in data["hot_characters"]]
    assert hot_ids == [str(c_a1.id), str(c_b1.id), str(c_c1.id), str(c_a2.id)]

    # chat_characters 按 chat_count 降序 (同对话数按 message_count 降序)
    chat_ids = [item["id"] for item in data["chat_characters"]]
    assert chat_ids == [str(c_b1.id), str(c_c1.id), str(c_a1.id), str(c_a2.id)]

    # top_creators 按 (hot_score_sum, follower_count, total_tips) 降序且仅统计公开作品
    top_creators = data["top_creators"]
    assert [item["user_id"] for item in top_creators] == [
        str(creator_a.id),
        str(creator_b.id),
        str(creator_c.id),
    ]
    assert top_creators[0]["username"] == "林汐工作室"
    assert top_creators[0]["character_count"] == 2
    assert top_creators[0]["follower_count"] == 1
    assert top_creators[0]["total_chats"] == 55
    assert top_creators[0]["total_tips"] == 400
    assert top_creators[0]["hot_score_sum"] == 250.0
    assert top_creators[1]["follower_count"] == 2
    assert top_creators[2]["follower_count"] == 0

    # limit 参数同时截断三个榜单
    assert resp_limited.status_code == 200
    limited_data = resp_limited.json()["data"]
    assert len(limited_data["hot_characters"]) == 2
    assert len(limited_data["chat_characters"]) == 2
    assert len(limited_data["top_creators"]) == 2


async def test_community_leaderboards_period_week_and_month_filters() -> None:
    """校验 period=week 与 period=month 按 updated_at 时间窗口正确过滤角色与创作者榜。"""
    db = InMemoryCommunityDB()
    now = datetime.now(UTC)

    creator_week, _ = _seed_user(db, username="本周活跃创作者")
    creator_month, _ = _seed_user(db, username="本月活跃创作者")
    creator_archive, _ = _seed_user(db, username="远古殿堂创作者")

    c_week, _ = _seed_character(
        db,
        creator_id=creator_week.id,
        name="本周新星",
        hot_score=60.0,
        chat_count=20,
        updated_at=now - timedelta(days=2),
    )
    c_month, _ = _seed_character(
        db,
        creator_id=creator_month.id,
        name="本月热门",
        hot_score=150.0,
        chat_count=80,
        updated_at=now - timedelta(days=15),
    )
    c_old, _ = _seed_character(
        db,
        creator_id=creator_archive.id,
        name="经典旧作",
        hot_score=500.0,
        chat_count=300,
        updated_at=now - timedelta(days=45),
    )

    app = _build_api_app(db)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        resp_week = await client.get("/api/v1/community/leaderboards", params={"period": "week"})
        resp_month = await client.get("/api/v1/community/leaderboards", params={"period": "month"})
        resp_all = await client.get("/api/v1/community/leaderboards", params={"period": "all"})

    assert resp_week.status_code == 200
    week_data = resp_week.json()["data"]
    assert week_data["period"] == "week"
    assert [c["id"] for c in week_data["hot_characters"]] == [str(c_week.id)]
    assert [c["id"] for c in week_data["chat_characters"]] == [str(c_week.id)]
    assert [u["user_id"] for u in week_data["top_creators"]] == [str(creator_week.id)]

    assert resp_month.status_code == 200
    month_data = resp_month.json()["data"]
    assert month_data["period"] == "month"
    assert [c["id"] for c in month_data["hot_characters"]] == [str(c_month.id), str(c_week.id)]
    assert [c["id"] for c in month_data["chat_characters"]] == [str(c_month.id), str(c_week.id)]
    assert [u["user_id"] for u in month_data["top_creators"]] == [
        str(creator_month.id),
        str(creator_week.id),
    ]

    assert resp_all.status_code == 200
    all_data = resp_all.json()["data"]
    assert [c["id"] for c in all_data["hot_characters"]] == [
        str(c_old.id),
        str(c_month.id),
        str(c_week.id),
    ]


# ---------------------------------------------------------------------------
# 2. GET /api/v1/community/creators/{creator_id} 创作者公开主页与关注态
# ---------------------------------------------------------------------------


async def test_creator_public_profile_anonymous_and_authenticated_follow_flow() -> None:
    """校验匿名资料聚合过滤草稿/私密卡, 以及登录后关注创作者的实时粉丝数与关注态。"""
    db = InMemoryCommunityDB()
    creator, _ = _seed_user(
        db,
        username="苍穹执笔人",
        bio="专注科幻与悬疑互动剧情",
        avatar_url="/api/v1/upload/files/avatars/creator-a.png",
        creator_level=7,
        player_level=12,
    )
    _visitor, visitor_token = _seed_user(db, username="星环访客", player_level=5)

    pub_high, _ = _seed_character(
        db,
        creator_id=creator.id,
        name="零号星图",
        status="published",
        chat_count=30,
        message_count=420,
        like_count=85,
        tip_total_coins=600,
        hot_score=240.0,
    )
    pub_low, _ = _seed_character(
        db,
        creator_id=creator.id,
        name="旧日钟楼",
        status="published",
        chat_count=12,
        message_count=180,
        like_count=25,
        tip_total_coins=150,
        hot_score=95.0,
    )
    # draft 与 private 作品必须被主页列表和统计口径排除
    _seed_character(
        db,
        creator_id=creator.id,
        name="秘密草稿",
        status="draft",
        chat_count=500,
        message_count=5000,
        like_count=500,
        tip_total_coins=5000,
        hot_score=999.0,
    )
    _seed_character(
        db,
        creator_id=creator.id,
        name="仅自己可见私密卡",
        status="private",
        chat_count=400,
        message_count=4000,
        like_count=400,
        tip_total_coins=4000,
        hot_score=888.0,
    )

    app = _build_api_app(db)
    auth_headers = {"Authorization": f"Bearer {visitor_token}"}
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        # 1) 匿名访问: 返回公开资料、0 粉丝、is_following=False 与仅公开角色统计
        resp_anon = await client.get(f"/api/v1/community/creators/{creator.id}")
        assert resp_anon.status_code == 200
        anon_data = resp_anon.json()["data"]
        assert anon_data["user_id"] == str(creator.id)
        assert anon_data["username"] == "苍穹执笔人"
        assert anon_data["bio"] == "专注科幻与悬疑互动剧情"
        assert anon_data["avatar_url"] == "/api/v1/upload/files/avatars/creator-a.png"
        assert anon_data["creator_level"] == 7
        assert anon_data["player_level"] == 12
        assert anon_data["follower_count"] == 0
        assert anon_data["is_following"] is False
        assert anon_data["character_count"] == 2
        assert anon_data["total_chats"] == 42
        assert anon_data["total_messages"] == 600
        assert anon_data["total_likes"] == 110
        assert anon_data["total_tips"] == 750
        assert [c["id"] for c in anon_data["characters"]] == [str(pub_high.id), str(pub_low.id)]

        # 2) 登录用户通过真实关注端点关注该创作者
        follow_resp = await client.post(
            f"/api/v1/characters/creators/{creator.id}/follow",
            headers=auth_headers,
        )
        assert follow_resp.status_code == 200
        assert follow_resp.json()["data"]["is_following"] is True
        assert follow_resp.json()["data"]["follower_count"] == 1

        # 3) 登录用户访问创作者主页返回 is_following=True 与实时 follower_count=1
        resp_authed = await client.get(
            f"/api/v1/community/creators/{creator.id}",
            headers=auth_headers,
        )
        assert resp_authed.status_code == 200
        authed_data = resp_authed.json()["data"]
        assert authed_data["is_following"] is True
        assert authed_data["follower_count"] == 1

        # 4) 匿名访问同步看到 follower_count=1 且 is_following=False
        resp_anon_after = await client.get(f"/api/v1/community/creators/{creator.id}")
        assert resp_anon_after.status_code == 200
        assert resp_anon_after.json()["data"]["follower_count"] == 1
        assert resp_anon_after.json()["data"]["is_following"] is False


async def test_creator_public_profile_returns_404_for_missing_or_deleted_user() -> None:
    """校验不存在的 UUID 与已注销创作者访问均返回 404。"""
    db = InMemoryCommunityDB()
    deleted_user, _ = _seed_user(db, username="已注销创作者", status="deleted")

    app = _build_api_app(db)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        resp_missing = await client.get(f"/api/v1/community/creators/{uuid.uuid4()}")
        resp_deleted = await client.get(f"/api/v1/community/creators/{deleted_user.id}")

    assert resp_missing.status_code == 404
    assert resp_deleted.status_code == 404


# ---------------------------------------------------------------------------
# 3. GET /api/v1/community/tags 题材分类与热门标签目录聚合
# ---------------------------------------------------------------------------


async def test_community_tags_directory_aggregates_categories_covers_and_tags() -> None:
    """校验 total_published_characters、题材分类计数与代表封面选取以及标签降序统计。"""
    db = InMemoryCommunityDB()
    creator, _ = _seed_user(db, username="专题测试作者")

    # sci-fi (2 张公开卡): 高热度有封面角色应作为代表封面
    _seed_character(
        db,
        creator_id=creator.id,
        name="深空回响",
        category="sci-fi",
        avatar_url="/api/v1/upload/files/avatars/scifi-top.png",
        tags=["星际", "剧情", "  悬疑 "],
        chat_count=120,
        hot_score=200.0,
    )
    _seed_character(
        db,
        creator_id=creator.id,
        name="轨道日志",
        category="sci-fi",
        avatar_url="/api/v1/upload/files/avatars/scifi-sub.png",
        tags=["星际", "慢热"],
        chat_count=30,
        hot_score=50.0,
    )

    # fantasy (2 张公开卡): 最高热度角色无封面时自动补位取次高热度有封面角色
    _seed_character(
        db,
        creator_id=creator.id,
        name="无封面秘境",
        category="fantasy",
        avatar_url="",
        tags=["剧情", "魔法"],
        chat_count=90,
        hot_score=300.0,
    )
    _seed_character(
        db,
        creator_id=creator.id,
        name="星辉法典",
        category="fantasy",
        avatar_url="/api/v1/upload/files/avatars/fantasy-cover.png",
        tags=["剧情", "星际", "   "],
        chat_count=40,
        hot_score=100.0,
    )

    # mystery (1 张公开卡)
    _seed_character(
        db,
        creator_id=creator.id,
        name="雾夜案卷",
        category="mystery",
        avatar_url="/api/v1/upload/files/avatars/mystery.png",
        tags=["悬疑"],
        chat_count=25,
        hot_score=80.0,
    )

    # 非公开角色不应计入总数、分类与标签
    _seed_character(
        db,
        creator_id=creator.id,
        name="草稿题材卡",
        category="hidden-draft",
        status="draft",
        tags=["草稿专属", "剧情"],
        chat_count=999,
    )
    _seed_character(
        db,
        creator_id=creator.id,
        name="封禁题材卡",
        category="hidden-banned",
        status="banned",
        tags=["封禁专属"],
        chat_count=999,
    )

    app = _build_api_app(db)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        resp = await client.get("/api/v1/community/tags")

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total_published_characters"] == 5

    categories = data["categories"]
    assert [c["category"] for c in categories] == ["fantasy", "sci-fi", "mystery"]
    cat_by_key = {c["category"]: c for c in categories}

    assert cat_by_key["sci-fi"]["character_count"] == 2
    assert cat_by_key["sci-fi"]["total_chats"] == 150
    assert cat_by_key["sci-fi"]["sample_cover_url"] == "/api/v1/upload/files/avatars/scifi-top.png"
    assert cat_by_key["sci-fi"]["sample_character_name"] == "深空回响"

    assert cat_by_key["fantasy"]["character_count"] == 2
    assert cat_by_key["fantasy"]["total_chats"] == 130
    assert (
        cat_by_key["fantasy"]["sample_cover_url"]
        == "/api/v1/upload/files/avatars/fantasy-cover.png"
    )
    assert cat_by_key["fantasy"]["sample_character_name"] == "星辉法典"

    assert cat_by_key["mystery"]["character_count"] == 1
    assert cat_by_key["mystery"]["total_chats"] == 25
    assert cat_by_key["mystery"]["sample_cover_url"] == "/api/v1/upload/files/avatars/mystery.png"

    tags = data["tags"]
    assert [(t["tag"], t["character_count"]) for t in tags] == [
        ("剧情", 3),
        ("星际", 3),
        ("悬疑", 2),
        ("慢热", 1),
        ("魔法", 1),
    ]
    tag_map = {t["tag"]: t for t in tags}
    assert tag_map["星际"]["sample_cover_url"] == "/api/v1/upload/files/avatars/scifi-top.png"
    assert tag_map["剧情"]["sample_cover_url"] == "/api/v1/upload/files/avatars/scifi-top.png"
    assert "草稿专属" not in tag_map
    assert "封禁专属" not in tag_map


# ---------------------------------------------------------------------------
# 4. GET /api/v1/community/presets 公开系统预设广场过滤与排序
# ---------------------------------------------------------------------------


async def test_community_public_presets_only_returns_active_system_presets() -> None:
    """校验仅返回 scope=system 且 is_active=True 的预设, 过滤停用系统预设与用户私有预设。"""
    db = InMemoryCommunityDB()
    now = datetime.now(UTC)
    owner, _ = _seed_user(db, username="私有预设作者")

    preset_sys_new = _seed_preset(
        db,
        scope="system",
        name="暗夜电影感叙事预设",
        description="偏电影镜头的长篇互动预设",
        is_default=False,
        is_active=True,
        updated_at=now,
    )
    preset_sys_default = _seed_preset(
        db,
        scope="system",
        name="叙梦官方均衡默认预设",
        description="全题材默认均衡配置",
        is_default=True,
        is_active=True,
        updated_at=now - timedelta(days=2),
    )
    preset_sys_older = _seed_preset(
        db,
        scope="system",
        name="轻快日常对话预设",
        description="轻量短回复节奏配置",
        is_default=False,
        is_active=True,
        updated_at=now - timedelta(days=1),
    )
    # 停用的系统预设必须被过滤
    _seed_preset(
        db,
        scope="system",
        name="已下线停用系统预设",
        is_default=False,
        is_active=False,
        updated_at=now + timedelta(hours=1),
    )
    # 用户私有预设即便启用且设为默认也严禁暴露到公开广场
    _seed_preset(
        db,
        scope="user",
        owner_user_id=owner.id,
        name="用户私有秘密预设",
        is_default=True,
        is_active=True,
        updated_at=now + timedelta(hours=2),
    )

    app = _build_api_app(db)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        resp = await client.get("/api/v1/community/presets")

    assert resp.status_code == 200
    items = resp.json()["data"]["items"]
    assert [item["id"] for item in items] == [
        str(preset_sys_default.id),
        str(preset_sys_new.id),
        str(preset_sys_older.id),
    ]
    assert [item["name"] for item in items] == [
        "叙梦官方均衡默认预设",
        "暗夜电影感叙事预设",
        "轻快日常对话预设",
    ]
    for item in items:
        assert item["scope"] == "system"
        assert item["is_active"] is True
        assert item["owner_user_id"] is None
