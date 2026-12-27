"""角色市场聚合筛选、详情字数、真实打赏榜、评论排序与会话活跃度单元测试。

纯内存隔离异步数据库与零外部依赖 FastAPI 测试客户端, 覆盖:
- GET /api/v1/characters/summary: 剧情/绅士分区统计、热门标签计数降序与非公开状态过滤;
- GET /api/v1/characters: is_nsfw 分区隔离、only_favorited (含未登录 401)、creator_name 模糊匹配、
  character_id 精确查找以及 sort=trend / sort=random 排序响应;
- GET /api/v1/characters/{id}: 人设与开场白聚合字数 setting_char_count 校验;
- POST /api/v1/characters/{id}/tip + GET /api/v1/characters/{id}/tips: 真实打赏流水聚合榜单;
- GET /api/v1/characters/{id}/comments?sort=latest|oldest: 排序方向、等级与累计打赏额回传;
- GET /api/v1/chat/sessions/activity: 会话计数、近 7 日柱状图长度与最近未归档续玩会话。
"""

from __future__ import annotations

import random
import re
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
from app.api.v1.chat import router as chat_router
from app.core.database import get_async_db
from app.core.rate_limit import clear_memory_buckets
from app.core.security import clear_memory_blacklist, create_client_access_token
from app.main import RequestIDMiddleware, _register_exception_handlers
from app.models.character import (
    Character,
    CharacterComment,
    CharacterFollow,
    CharacterInteraction,
    CharacterMetrics,
)
from app.models.chat import ChatMessage, ChatSession, StoryBranch
from app.models.user import User, UserProfile, UserWallet, WalletTransaction
from app.models.world_book import WorldBook, WorldBookEntry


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

    def one(self) -> Any:
        assert len(self._rows) == 1, f"期望恰好 1 行结果, 实际 {len(self._rows)}"
        return self._rows[0]

    def all(self) -> list[Any]:
        return list(self._rows)

    def scalars(self) -> _FakeScalarResult:
        return _FakeScalarResult(self._rows)


def _ilike_match(actual: object, pattern: object) -> bool:
    """模拟 PostgreSQL ILIKE (含转义反斜杠与 % / _ 通配符) 的大小写无关匹配。"""
    if not isinstance(actual, str) or not isinstance(pattern, str):
        return False
    regex_parts: list[str] = ["^"]
    idx = 0
    length = len(pattern)
    while idx < length:
        ch = pattern[idx]
        if ch == "\\" and idx + 1 < length:
            regex_parts.append(re.escape(pattern[idx + 1]))
            idx += 2
            continue
        if ch == "%":
            regex_parts.append(".*")
        elif ch == "_":
            regex_parts.append(".")
        else:
            regex_parts.append(re.escape(ch))
        idx += 1
    regex_parts.append("$")
    return re.match("".join(regex_parts), actual, flags=re.IGNORECASE | re.DOTALL) is not None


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

    # Grouping 包装节点
    inner = getattr(expr, "element", None)
    op = getattr(expr, "operator", None)
    if inner is not None and op is not None:
        op_name = getattr(op, "__name__", str(op))
        if op_name in ("inv", "not_", "neg"):
            return not _eval_clause(obj, inner)
        return _eval_clause(obj, inner)
    if inner is not None and getattr(expr, "left", None) is None:
        return _eval_clause(obj, inner)

    # AND / OR 组合子句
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
    if op_name == "ilike_op":
        return _ilike_match(actual, val)
    if "contains" in op_name:
        if isinstance(actual, list) and isinstance(val, list):
            return all(item in actual for item in val)
        return False
    return True


def _matches_where(obj: Any, stmt: Any) -> bool:
    """判断内存 ORM 实体是否满足 Select 语句的全部 WHERE 谓词。"""
    return all(_eval_clause(obj, criterion) for criterion in getattr(stmt, "_where_criteria", ()))


class InMemoryMarketActivityDB:
    """面向市场聚合、真实打赏榜、评论与会话活跃度测试的进程内异步数据库桩。"""

    def __init__(self) -> None:
        self.users: list[User] = []
        self.profiles: list[UserProfile] = []
        self.wallets: list[UserWallet] = []
        self.wallet_transactions: list[WalletTransaction] = []
        self.characters: list[Character] = []
        self.metrics: list[CharacterMetrics] = []
        self.interactions: list[CharacterInteraction] = []
        self.comments: list[CharacterComment] = []
        self.follows: list[CharacterFollow] = []
        self.world_books: list[WorldBook] = []
        self.world_book_entries: list[WorldBookEntry] = []
        self.chat_sessions: list[ChatSession] = []
        self.story_branches: list[StoryBranch] = []
        self.chat_messages: list[ChatMessage] = []
        self.commit_count: int = 0
        self.flush_count: int = 0

    def _store_for(self, entity: type[Any]) -> list[Any]:
        mapping: dict[type[Any], list[Any]] = {
            User: self.users,
            UserProfile: self.profiles,
            UserWallet: self.wallets,
            WalletTransaction: self.wallet_transactions,
            Character: self.characters,
            CharacterMetrics: self.metrics,
            CharacterInteraction: self.interactions,
            CharacterComment: self.comments,
            CharacterFollow: self.follows,
            WorldBook: self.world_books,
            WorldBookEntry: self.world_book_entries,
            ChatSession: self.chat_sessions,
            StoryBranch: self.story_branches,
            ChatMessage: self.chat_messages,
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
            ("FROM world_book_entries", WorldBookEntry),
            ("FROM world_books", WorldBook),
            ("FROM character_interactions", CharacterInteraction),
            ("FROM character_comments", CharacterComment),
            ("FROM character_follows", CharacterFollow),
            ("FROM character_metrics", CharacterMetrics),
            ("FROM characters", Character),
            ("FROM wallet_transactions", WalletTransaction),
            ("FROM user_wallets", UserWallet),
            ("FROM user_profiles", UserProfile),
            ("FROM users", User),
            ("FROM chat_messages", ChatMessage),
            ("FROM story_branches", StoryBranch),
            ("FROM chat_sessions", ChatSession),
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
            for u in rows:
                if u.id in prof_map:
                    u.profile = prof_map[u.id]
                if u.id in wallet_map:
                    u.wallet = wallet_map[u.id]
        elif entity is Character:
            metrics_map = {m.character_id: m for m in self.metrics}
            for char in rows:
                char.metrics = metrics_map.get(char.id, char.metrics)

    def _sort_rows(self, entity: type[Any], rows: list[Any], sql_lower: str) -> list[Any]:
        """根据编译后 SQL 的 ORDER BY 子句执行内存排序。"""
        order_idx = sql_lower.rfind("order by ")
        order_part = sql_lower[order_idx:] if order_idx >= 0 else ""

        if entity is Character:
            if "random()" in order_part:
                return random.sample(rows, len(rows))
            if "character_metrics.message_count" in order_part:
                def _trend_key(c: Character) -> tuple[int, datetime]:
                    m = c.metrics
                    score = (
                        (m.message_count * 2 + m.like_count * 5 + m.favorite_count * 8)
                        if m is not None
                        else 0
                    )
                    return (score, c.updated_at)

                return sorted(rows, key=_trend_key, reverse=True)
            if "character_metrics.hot_score" in order_part:
                return sorted(
                    rows,
                    key=lambda c: (c.metrics.hot_score if c.metrics else 0.0, c.created_at),
                    reverse=True,
                )
            if "characters.created_at desc" in order_part:
                return sorted(rows, key=lambda c: (c.created_at, c.id), reverse=True)
        elif entity is CharacterComment:
            is_asc = "character_comments.created_at asc" in order_part
            return sorted(rows, key=lambda r: (r.created_at, r.id), reverse=not is_asc)
        elif entity is ChatSession:
            epoch = datetime.min.replace(tzinfo=UTC)
            return sorted(
                rows,
                key=lambda s: (
                    s.last_message_at is not None,
                    s.last_message_at or epoch,
                    s.updated_at or epoch,
                ),
                reverse=True,
            )
        elif entity in (UserWallet, UserProfile) and "user_id asc" in order_part:
            return sorted(rows, key=lambda r: r.user_id)
        elif entity is WorldBook and "created_at desc" in order_part:
            return sorted(rows, key=lambda r: r.created_at, reverse=True)
        return rows

    async def execute(self, stmt: Any) -> _FakeExecuteResult:
        compiled = stmt.compile(dialect=postgresql.dialect())
        sql_text = str(compiled)
        sql_lower = sql_text.lower()
        col_descs = list(getattr(stmt, "column_descriptions", ()))
        entity = col_descs[0].get("entity") if col_descs else None
        if entity is None:
            entity = self._infer_entity(sql_text)

        matched = [r for r in self._store_for(entity) if _matches_where(r, stmt)]
        self._hydrate_relations(entity, matched)

        # 1) 角色广场 summary 双列投影 (is_nsfw, tags)
        if entity is Character and len(col_descs) == 2:
            names = [getattr(d.get("expr"), "name", "") for d in col_descs]
            if names == ["is_nsfw", "tags"]:
                return _FakeExecuteResult([(c.is_nsfw, c.tags) for c in matched])

        # 2) 打赏榜总聚合查询 (total_coins, total_tips, unique_supporters)
        if entity is WalletTransaction and len(col_descs) == 3 and "count(distinct" in sql_lower:
            total_coins = sum(abs(tx.amount) for tx in matched)
            total_tips = len(matched)
            unique_supporters = len({tx.user_id for tx in matched})
            return _FakeExecuteResult([(total_coins, total_tips, unique_supporters)])

        # 3) 打赏榜或评论打赏额 GROUP BY user_id 聚合查询
        if entity is WalletTransaction and "group by" in sql_lower:
            by_user: dict[uuid.UUID, list[WalletTransaction]] = defaultdict(list)
            for tx in matched:
                by_user[tx.user_id].append(tx)
            if len(col_descs) == 4:
                grouped_4 = [
                    (
                        uid,
                        sum(abs(tx.amount) for tx in txs),
                        len(txs),
                        max(tx.created_at for tx in txs),
                    )
                    for uid, txs in by_user.items()
                ]
                grouped_4.sort(key=lambda item: item[1], reverse=True)
                limit_val = getattr(stmt, "_limit_clause", None)
                if limit_val is not None:
                    grouped_4 = grouped_4[: int(getattr(limit_val, "value", len(grouped_4)))]
                return _FakeExecuteResult(grouped_4)
            if len(col_descs) == 2:
                grouped_2 = [
                    (uid, sum(abs(tx.amount) for tx in txs)) for uid, txs in by_user.items()
                ]
                return _FakeExecuteResult(grouped_2)

        # 4) 普通 COUNT(*) 标量查询
        if len(col_descs) == 1 and "count(" in sql_lower and "group by" not in sql_lower:
            return _FakeExecuteResult([len(matched)])

        # 5) 常规排序、分页与单列投影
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
    db: InMemoryMarketActivityDB,
    *,
    username: str,
    player_level: int = 1,
    creator_level: int = 1,
    star_coins: int = 5000,
    moon_gems: int = 200,
) -> tuple[User, str]:
    """创建内存用户、资料、钱包并签发真实 C 端 JWT 访问令牌。"""
    now = datetime.now(UTC)
    uid = uuid.uuid4()
    user = User(
        id=uid,
        email=f"{uid.hex[:8]}@spikeai.dev",
        hashed_password="hashed-demo-password",
        status="active",
        token_version=1,
        invite_code=uid.hex[:8].upper(),
        created_at=now,
        updated_at=now,
    )
    profile = UserProfile(
        user_id=uid,
        username=username,
        avatar_url="/api/v1/upload/files/avatars/demo.png",
        bio="测试账号",
        player_level=player_level,
        player_xp=max(0, (player_level - 1) * 1000),
        creator_level=creator_level,
        creator_xp=max(0, (creator_level - 1) * 1000),
        created_at=now,
        updated_at=now,
    )
    wallet = UserWallet(
        user_id=uid,
        star_coins=star_coins,
        moon_gems=moon_gems,
        version=0,
        created_at=now,
        updated_at=now,
    )
    user.profile = profile
    user.wallet = wallet
    db.add_all([user, profile, wallet])
    token, _jti, _exp = create_client_access_token(user.id, user.token_version)
    return user, token


def _seed_character(
    db: InMemoryMarketActivityDB,
    *,
    creator_id: uuid.UUID,
    name: str,
    category: str = "sci-fi",
    is_nsfw: bool = False,
    status: str = "published",
    tags: list[str] | None = None,
    message_count: int = 0,
    like_count: int = 0,
    favorite_count: int = 0,
    hot_score: float = 0.0,
    description: str = "角色背景人设描述文本",
    first_message: str = "你好, 欢迎来到观测站。",
) -> tuple[Character, CharacterMetrics]:
    """向内存库写入角色卡与配套指标行。"""
    now = datetime.now(UTC)
    cid = uuid.uuid4()
    char = Character(
        id=cid,
        creator_id=creator_id,
        name=name,
        tagline=f"{name} 副标题",
        category=category,
        avatar_url="/api/v1/upload/files/avatars/poster.png",
        banner_url="",
        description=description,
        personality="冷静细腻",
        scenario="暗夜观测室",
        first_message=first_message,
        alternate_greetings=["备用开场白甲", "备用开场白乙"],
        example_dialogues="<START>\n{{user}}: 你好\n{{char}}: 星轨平稳。",
        system_prompt="保持沉浸叙事风格。",
        post_history_instructions="回复自然连贯。",
        creator_notes="创作者说明",
        prologue_html="",
        tags=list(tags or []),
        extensions={},
        character_version="1.0.0",
        spec_version="v3",
        is_nsfw=is_nsfw,
        status=status,
        review_note="",
        published_at=now if status == "published" else None,
        source_card_sha256="",
        created_at=now,
        updated_at=now,
    )
    metrics = CharacterMetrics(
        character_id=cid,
        view_count=10,
        chat_count=5,
        message_count=message_count,
        like_count=like_count,
        favorite_count=favorite_count,
        comment_count=0,
        rating_count=0,
        rating_sum=0,
        tip_total_coins=0,
        hot_score=hot_score,
        created_at=now,
        updated_at=now,
    )
    char.metrics = metrics
    db.add_all([char, metrics])
    return char, metrics


def _build_api_app(db: InMemoryMarketActivityDB) -> FastAPI:
    """挂载真实 character 与 chat 路由及统一异常处理器, 仅注入内存数据库会话。"""
    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)
    _register_exception_handlers(app)
    app.include_router(character_router, prefix="/api/v1")
    app.include_router(chat_router, prefix="/api/v1")

    async def _override_db() -> AsyncIterator[InMemoryMarketActivityDB]:
        yield db

    app.dependency_overrides[get_async_db] = _override_db
    return app


# ---------------------------------------------------------------------------
# 1. GET /api/v1/characters/summary 分区统计与热门标签排序
# ---------------------------------------------------------------------------


async def test_character_market_summary_counts_and_hot_tags_filters_unpublished() -> None:
    """校验 summary 准确统计公开剧情/绅士卡数与热门标签降序, 并过滤非公开状态。"""
    db = InMemoryMarketActivityDB()
    creator, _ = _seed_user(db, username="林汐工作室", creator_level=6)

    # 3 张公开剧情卡 + 2 张公开绅士卡
    _seed_character(db, creator_id=creator.id, name="剧情甲", is_nsfw=False, tags=["剧情", "悬疑"])
    _seed_character(
        db, creator_id=creator.id, name="剧情乙", is_nsfw=False, tags=["剧情", "高自由度"]
    )
    _seed_character(
        db, creator_id=creator.id, name="剧情丙", is_nsfw=False, tags=["剧情", "悬疑", "多结局"]
    )
    _seed_character(db, creator_id=creator.id, name="绅士甲", is_nsfw=True, tags=["高自由度"])
    _seed_character(db, creator_id=creator.id, name="绅士乙", is_nsfw=True, tags=["悬疑"])

    # draft / private / banned 角色必须被过滤, 不计入总数与标签统计
    _seed_character(
        db, creator_id=creator.id, name="草稿卡", status="draft", tags=["草稿专属", "剧情"]
    )
    _seed_character(
        db, creator_id=creator.id, name="私有卡", status="private", is_nsfw=True, tags=["私有专属"]
    )
    _seed_character(
        db, creator_id=creator.id, name="封禁卡", status="banned", tags=["封禁专属"]
    )

    app = _build_api_app(db)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        resp = await client.get("/api/v1/characters/summary")

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["story_count"] == 3
    assert data["nsfw_count"] == 2
    assert data["total_count"] == 5

    hot_tags = data["hot_tags"]
    tag_map = {item["tag"]: item["count"] for item in hot_tags}
    assert tag_map == {"剧情": 3, "悬疑": 3, "高自由度": 2, "多结局": 1}
    counts = [item["count"] for item in hot_tags]
    assert counts == sorted(counts, reverse=True)
    for hidden_tag in ("草稿专属", "私有专属", "封禁专属"):
        assert hidden_tag not in tag_map


# ---------------------------------------------------------------------------
# 2. GET /api/v1/characters 新增过滤与排序能力
# ---------------------------------------------------------------------------


async def test_list_characters_filters_partition_favorited_creator_id_and_sort() -> None:
    """校验 is_nsfw、only_favorited (含 401)、creator_name、character_id 与 trend/random 排序。"""
    db = InMemoryMarketActivityDB()
    creator_a, _ = _seed_user(db, username="林汐工作室", creator_level=6)
    creator_b, _ = _seed_user(db, username="星海织梦社", creator_level=4)
    player, player_token = _seed_user(db, username="星环旅人", player_level=11)

    c_story_low, _ = _seed_character(
        db,
        creator_id=creator_a.id,
        name="苍穹观测站",
        is_nsfw=False,
        message_count=10,
        like_count=2,
        favorite_count=1,
        hot_score=50.0,
    )
    c_story_high, _ = _seed_character(
        db,
        creator_id=creator_b.id,
        name="长安夜雨",
        is_nsfw=False,
        message_count=200,
        like_count=40,
        favorite_count=30,
        hot_score=20.0,
    )
    c_nsfw, _ = _seed_character(
        db,
        creator_id=creator_a.id,
        name="绯红假面",
        is_nsfw=True,
        message_count=50,
        like_count=10,
        favorite_count=10,
        hot_score=90.0,
    )

    now = datetime.now(UTC)
    db.add(
        CharacterInteraction(
            id=uuid.uuid4(),
            user_id=player.id,
            character_id=c_story_low.id,
            is_liked=False,
            is_favorited=True,
            rating=None,
            created_at=now,
            updated_at=now,
        )
    )

    app = _build_api_app(db)
    auth_headers = {"Authorization": f"Bearer {player_token}"}
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        # 1) is_nsfw=false vs is_nsfw=true 分区隔离
        resp_sfw = await client.get("/api/v1/characters", params={"is_nsfw": "false"})
        assert resp_sfw.status_code == 200
        sfw_ids = {item["id"] for item in resp_sfw.json()["data"]["items"]}
        assert sfw_ids == {str(c_story_low.id), str(c_story_high.id)}

        resp_nsfw = await client.get("/api/v1/characters", params={"is_nsfw": "true"})
        assert resp_nsfw.status_code == 200
        nsfw_ids = {item["id"] for item in resp_nsfw.json()["data"]["items"]}
        assert nsfw_ids == {str(c_nsfw.id)}

        # 2) only_favorited=true 未登录返回 401, 登录后仅返回已收藏角色
        resp_fav_unauth = await client.get("/api/v1/characters", params={"only_favorited": "true"})
        assert resp_fav_unauth.status_code == 401

        resp_fav = await client.get(
            "/api/v1/characters",
            params={"only_favorited": "true"},
            headers=auth_headers,
        )
        assert resp_fav.status_code == 200
        fav_items = resp_fav.json()["data"]["items"]
        assert [item["id"] for item in fav_items] == [str(c_story_low.id)]

        # 3) creator_name 模糊匹配创作者昵称
        resp_creator = await client.get("/api/v1/characters", params={"creator_name": "织梦"})
        assert resp_creator.status_code == 200
        assert [item["id"] for item in resp_creator.json()["data"]["items"]] == [
            str(c_story_high.id)
        ]

        # 4) character_id 精确匹配单卡
        resp_exact = await client.get(
            "/api/v1/characters", params={"character_id": str(c_nsfw.id)}
        )
        assert resp_exact.status_code == 200
        assert [item["id"] for item in resp_exact.json()["data"]["items"]] == [str(c_nsfw.id)]

        # 5) sort=trend 按互动趋势权重降序, sort=random 正常返回全部候选
        resp_trend = await client.get("/api/v1/characters", params={"sort": "trend"})
        assert resp_trend.status_code == 200
        trend_ids = [item["id"] for item in resp_trend.json()["data"]["items"]]
        assert trend_ids == [str(c_story_high.id), str(c_nsfw.id), str(c_story_low.id)]

        resp_random = await client.get("/api/v1/characters", params={"sort": "random"})
        assert resp_random.status_code == 200
        random_ids = {item["id"] for item in resp_random.json()["data"]["items"]}
        assert random_ids == {str(c_story_low.id), str(c_story_high.id), str(c_nsfw.id)}


# ---------------------------------------------------------------------------
# 3. GET /api/v1/characters/{id} 设定总字数校验
# ---------------------------------------------------------------------------


async def test_character_detail_returns_positive_setting_char_count() -> None:
    """校验角色详情返回准确且大于 0 的 setting_char_count 聚合设定字数。"""
    db = InMemoryMarketActivityDB()
    creator, _ = _seed_user(db, username="林汐工作室")
    char, _ = _seed_character(
        db,
        creator_id=creator.id,
        name="苍穹观测站 · 零号星图",
        description="深空观测站的自动化星图守护者, 记录每一颗偏离轨道的星辰。",
        first_message="穹顶缓缓开启, 零号星图在你眼前展开淡金色光幕。",
    )

    expected_count = sum(
        len((getattr(char, col, "") or "").strip())
        for col in (
            "description",
            "personality",
            "scenario",
            "first_message",
            "example_dialogues",
            "system_prompt",
            "post_history_instructions",
        )
    ) + sum(len(g.strip()) for g in char.alternate_greetings)

    app = _build_api_app(db)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        resp = await client.get(f"/api/v1/characters/{char.id}")

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["setting_char_count"] > 0
    assert data["setting_char_count"] == expected_count


# ---------------------------------------------------------------------------
# 4. POST /{id}/tip + GET /{id}/tips 真实打赏榜聚合
# ---------------------------------------------------------------------------


async def test_character_tips_leaderboard_aggregates_real_tip_transactions() -> None:
    """通过真实打赏接口写入流水后, 校验打赏榜总额、笔数、独立人数与降序排名。"""
    db = InMemoryMarketActivityDB()
    creator, _ = _seed_user(db, username="林汐工作室", creator_level=6, star_coins=1000)
    fan_a, token_a = _seed_user(db, username="星环旅人", player_level=11, star_coins=5000)
    fan_b, token_b = _seed_user(db, username="夜航书客", player_level=8, star_coins=5000)
    char, _ = _seed_character(db, creator_id=creator.id, name="苍穹观测站 · 零号星图")

    app = _build_api_app(db)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        # 玩家 A 打赏两次: 100 + 250 = 350
        r1 = await client.post(
            f"/api/v1/characters/{char.id}/tip",
            headers={"Authorization": f"Bearer {token_a}", "Idempotency-Key": "tip-unit-a-001"},
            json={"currency": "star", "amount": 100, "note": "首笔支持"},
        )
        assert r1.status_code == 200

        r2 = await client.post(
            f"/api/v1/characters/{char.id}/tip",
            headers={"Authorization": f"Bearer {token_a}", "Idempotency-Key": "tip-unit-a-002"},
            json={"currency": "star", "amount": 250, "note": "剧情太精彩"},
        )
        assert r2.status_code == 200

        # 玩家 B 单笔打赏 500 -> 应排在榜首
        r3 = await client.post(
            f"/api/v1/characters/{char.id}/tip",
            headers={"Authorization": f"Bearer {token_b}", "Idempotency-Key": "tip-unit-b-001"},
            json={"currency": "star", "amount": 500, "note": "重磅打赏"},
        )
        assert r3.status_code == 200

        resp = await client.get(f"/api/v1/characters/{char.id}/tips")

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["character_id"] == str(char.id)
    assert data["total_coins"] == 850
    assert data["total_tip_count"] == 3
    assert data["unique_supporters"] == 2

    items = data["items"]
    assert len(items) == 2
    assert items[0]["user_id"] == str(fan_b.id)
    assert items[0]["username"] == "夜航书客"
    assert items[0]["total_amount"] == 500
    assert items[0]["tip_count"] == 1
    assert items[1]["user_id"] == str(fan_a.id)
    assert items[1]["username"] == "星环旅人"
    assert items[1]["total_amount"] == 350
    assert items[1]["tip_count"] == 2


# ---------------------------------------------------------------------------
# 5. GET /api/v1/characters/{id}/comments?sort=latest|oldest
# ---------------------------------------------------------------------------


async def test_character_comments_sort_order_levels_and_tipped_total() -> None:
    """校验评论 latest/oldest 排序方向以及 player_level、creator_level 与 tipped_total。"""
    db = InMemoryMarketActivityDB()
    creator, _ = _seed_user(db, username="林汐工作室", player_level=12, creator_level=6)
    supporter, supporter_token = _seed_user(
        db, username="星环旅人", player_level=11, creator_level=2, star_coins=4000
    )
    reader, _ = _seed_user(db, username="静默读者", player_level=5, creator_level=3)
    char, _ = _seed_character(db, creator_id=creator.id, name="长安夜雨 · 锦衣卫密档")

    t0 = datetime.now(UTC) - timedelta(hours=3)
    c_old = CharacterComment(
        id=uuid.uuid4(),
        character_id=char.id,
        user_id=supporter.id,
        parent_id=None,
        content="最早发布的深度剧情评析",
        is_deleted=False,
        created_at=t0,
        updated_at=t0,
    )
    c_mid = CharacterComment(
        id=uuid.uuid4(),
        character_id=char.id,
        user_id=creator.id,
        parent_id=c_old.id,
        content="感谢旅人的细读与支持",
        is_deleted=False,
        created_at=t0 + timedelta(hours=1),
        updated_at=t0 + timedelta(hours=1),
    )
    c_new = CharacterComment(
        id=uuid.uuid4(),
        character_id=char.id,
        user_id=reader.id,
        parent_id=None,
        content="最新打卡一条评论",
        is_deleted=False,
        created_at=t0 + timedelta(hours=2),
        updated_at=t0 + timedelta(hours=2),
    )
    c_deleted = CharacterComment(
        id=uuid.uuid4(),
        character_id=char.id,
        user_id=reader.id,
        parent_id=None,
        content="已软删评论不应返回",
        is_deleted=True,
        created_at=t0 + timedelta(hours=3),
        updated_at=t0 + timedelta(hours=3),
    )
    db.add_all([c_old, c_mid, c_new, c_deleted])

    app = _build_api_app(db)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        # 先产生一笔真实打赏以验证 tipped_total 实时聚合
        tip_resp = await client.post(
            f"/api/v1/characters/{char.id}/tip",
            headers={
                "Authorization": f"Bearer {supporter_token}",
                "Idempotency-Key": "tip-comment-check-001",
            },
            json={"currency": "star", "amount": 320, "note": "支持密档线"},
        )
        assert tip_resp.status_code == 200

        resp_latest = await client.get(
            f"/api/v1/characters/{char.id}/comments", params={"sort": "latest"}
        )
        resp_oldest = await client.get(
            f"/api/v1/characters/{char.id}/comments", params={"sort": "oldest"}
        )

    assert resp_latest.status_code == 200
    assert resp_oldest.status_code == 200

    latest_items = resp_latest.json()["data"]["items"]
    oldest_items = resp_oldest.json()["data"]["items"]
    assert [item["id"] for item in latest_items] == [str(c_new.id), str(c_mid.id), str(c_old.id)]
    assert [item["id"] for item in oldest_items] == [str(c_old.id), str(c_mid.id), str(c_new.id)]

    by_id = {item["id"]: item for item in latest_items}
    assert by_id[str(c_old.id)]["player_level"] == 11
    assert by_id[str(c_old.id)]["creator_level"] == 2
    assert by_id[str(c_old.id)]["tipped_total"] == 320

    assert by_id[str(c_mid.id)]["player_level"] == 12
    assert by_id[str(c_mid.id)]["creator_level"] == 6
    assert by_id[str(c_mid.id)]["tipped_total"] == 0

    assert by_id[str(c_new.id)]["player_level"] == 5
    assert by_id[str(c_new.id)]["creator_level"] == 3
    assert by_id[str(c_new.id)]["tipped_total"] == 0


# ---------------------------------------------------------------------------
# 6. GET /api/v1/chat/sessions/activity 7 日活跃度与最近未归档会话
# ---------------------------------------------------------------------------


async def test_chat_session_activity_summary_7day_bars_and_latest_unarchived() -> None:
    """校验会话活动聚合、7 日柱状图恒定长度与 latest_session 忽略已归档会话。"""
    db = InMemoryMarketActivityDB()
    creator, _ = _seed_user(db, username="林汐工作室")
    player, player_token = _seed_user(db, username="星环旅人", player_level=11)
    other_user, _ = _seed_user(db, username="他山旅人")

    char_active, _ = _seed_character(db, creator_id=creator.id, name="苍穹观测站 · 零号星图")
    char_pinned, _ = _seed_character(db, creator_id=creator.id, name="长安夜雨 · 锦衣卫密档")
    char_archived, _ = _seed_character(db, creator_id=creator.id, name="暮光学院 · 炼金术士艾琳")

    now = datetime.now(UTC)

    def _add_session(
        user_id: uuid.UUID,
        character_id: uuid.UUID,
        title: str,
        *,
        is_pinned: bool = False,
        is_archived: bool = False,
        last_msg_at: datetime,
        msg_offsets_days: list[tuple[int, bool]],
    ) -> ChatSession:
        sid = uuid.uuid4()
        bid = uuid.uuid4()
        sess = ChatSession(
            id=sid,
            user_id=user_id,
            character_id=character_id,
            title=title,
            active_branch_id=bid,
            mounted_worldbook_ids=[],
            message_count=sum(1 for _, deleted in msg_offsets_days if not deleted),
            is_pinned=is_pinned,
            is_archived=is_archived,
            last_message_at=last_msg_at,
            created_at=last_msg_at - timedelta(days=5),
            updated_at=last_msg_at,
        )
        branch = StoryBranch(
            id=bid,
            session_id=sid,
            name="主线剧情",
            is_default=True,
            status="active",
            created_at=sess.created_at,
            updated_at=last_msg_at,
        )
        db.add_all([sess, branch])
        for days_ago, is_deleted in msg_offsets_days:
            ts = now - timedelta(days=days_ago, minutes=15)
            db.add(
                ChatMessage(
                    id=uuid.uuid4(),
                    session_id=sid,
                    branch_id=bid,
                    parent_message_id=None,
                    role="assistant",
                    content="对话消息节点",
                    status="completed",
                    is_deleted=is_deleted,
                    created_at=ts,
                    updated_at=ts,
                )
            )
        return sess

    # 最近未归档会话 (今天有 2 条有效消息 + 1 条软删消息, 昨天 1 条)
    s_latest_active = _add_session(
        player.id,
        char_active.id,
        "零号星图续玩线",
        last_msg_at=now - timedelta(hours=2),
        msg_offsets_days=[(0, False), (0, False), (0, True), (1, False)],
    )
    # 较早的置顶活跃会话 (3 天前 2 条 + 10 天前 1 条超窗消息)
    _add_session(
        player.id,
        char_pinned.id,
        "长安密档置顶线",
        is_pinned=True,
        last_msg_at=now - timedelta(days=3),
        msg_offsets_days=[(3, False), (3, False), (10, False)],
    )
    # 已归档会话: 即便 last_message_at 更晚, 也不得成为 latest_session
    _add_session(
        player.id,
        char_archived.id,
        "已归档炼金记录",
        is_archived=True,
        last_msg_at=now - timedelta(minutes=5),
        msg_offsets_days=[(2, False)],
    )
    # 其他用户会话: 严禁串入当前用户统计
    _add_session(
        other_user.id,
        char_active.id,
        "他人会话",
        last_msg_at=now,
        msg_offsets_days=[(0, False), (0, False)],
    )

    app = _build_api_app(db)
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        # 未认证返回 401
        resp_unauth = await client.get("/api/v1/chat/sessions/activity")
        assert resp_unauth.status_code == 401

        resp = await client.get(
            "/api/v1/chat/sessions/activity",
            headers={"Authorization": f"Bearer {player_token}"},
        )

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total_sessions"] == 3
    assert data["active_sessions"] == 2
    assert data["archived_sessions"] == 1
    assert data["week_total_messages"] == 6

    daily = data["daily_counts"]
    assert len(daily) == 7
    assert sum(point["message_count"] for point in daily) == 6
    assert daily[-1]["message_count"] == 2

    latest = data["latest_session"]
    assert latest is not None
    assert latest["id"] == str(s_latest_active.id)
    assert latest["is_archived"] is False
    assert latest["character"]["name"] == "苍穹观测站 · 零号星图"
