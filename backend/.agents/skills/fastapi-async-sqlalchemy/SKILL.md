---
name: fastapi-async-sqlalchemy
description: SpikeAI v2 后端异步工程规范：FastAPI + SQLAlchemy 2.0 Async + 三段短事务 SSE + 行锁升序防死锁 + 单轨 Alembic 禁 create_all + PyJWT 双端隔离与 MultiFernet 密钥加密。仅在处理 backend/ 目录 Python 代码时生效。
---

# FastAPI + SQLAlchemy 2.0 Async 后端工程规范

本规范仅适用于 `backend/` 异步控制面代码（Python `>= 3.12`、`uv`、`mypy --strict`、`ruff`）。

---

## 一、 SQLAlchemy 2.0 强类型 ORM 与防 N+1

1. **DeclarativeBase + `Mapped`**：全部 ORM 实体必须使用 `Mapped[T]` 与 `mapped_column(...)`，严禁使用 1.x 旧式 `Column(...)`。
2. **主键与时间规范**：主键统一使用 `UUID`；时间字段统一使用 `DateTime(timezone=True)` + `server_default=func.now()`（UTC）。
3. **显式预加载防 `MissingGreenlet`**：异步查询严禁依赖隐式懒加载，一对多/多对一关联必须显式使用 `selectinload(...)` 或 `joinedload(...)`。
4. **单轨 Alembic 迁移与禁运行期 DDL**：
   * 严禁在应用代码或启动钩子中调用 `Base.metadata.create_all()` 或拼装动态 DDL；
   * 全部建表、索引、外键、约束与 `POSTGRES_APP_USER` 权限回收脚本唯一纳入 `backend/migrations/versions/` 单轨管理，并编写可逆 `downgrade()`；
   * 审计日志表与资金流水账本表必须在迁移中对运行时账号 `POSTGRES_APP_USER` 显式执行 `REVOKE UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER`。

---

## 二、 三段短事务 SSE 铁律（推流期间零 DB 连接占用）

流式对话接口严禁在持有 `AsyncSession` 或数据库事务期间等待上游模型流式响应。必须严格按三段短事务拆分：

```python
async def stream_dialogue_reply(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    user_id: UUID,
    idempotency_key: str,
    estimated_cost: int,
    stream_ctx: StreamContext,
) -> AsyncIterator[str]:
    """三段短事务 SSE 标准范式。

    Usage:
        return StreamingResponse(
            stream_dialogue_reply(...),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    """
    # Stage 1: 短事务准入、幂等占坑与悲观行锁预冻结（立即提交并释放连接）
    async with session_factory() as db:
        async with db.begin():
            hold = await reserve_balance_with_lock(
                db=db,
                user_id=user_id,
                idempotency_key=idempotency_key,
                estimated_cost=estimated_cost,
            )

    # Stage 2: 无 DB 连接纯异步推流（支持 Redis Abort 中断总线）
    usage_tokens = 0
    chunks: list[str] = []
    finish_reason = "stop"
    try:
        yield format_sse_event("meta", {"stream_id": str(hold.stream_id)})
        async for piece in gateway_stream(stream_ctx):
            if await is_stream_aborted(hold.stream_id):
                finish_reason = "aborted"
                break
            chunks.append(piece.text)
            usage_tokens = piece.total_tokens
            yield format_sse_event("delta", {"delta": piece.text})
    except Exception:
        # Stage 3 (异常路径): 独立短事务全额解冻并记录审计
        async with session_factory() as db:
            async with db.begin():
                await release_balance_hold(db=db, hold_id=hold.id)
        raise

    # Stage 3 (正常/中止路径): 独立短事务落盘消息、实扣并退差
    async with session_factory() as db:
        async with db.begin():
            settlement = await settle_hold_and_persist_message(
                db=db,
                hold_id=hold.id,
                content="".join(chunks),
                usage_tokens=usage_tokens,
                finish_reason=finish_reason,
            )
    yield format_sse_event("done", settlement.model_dump(mode="json"))
```

---

## 三、 CSO 资金悲观行锁与有序防死锁

1. 任何余额变动必须使用 `select(Wallet).where(...).with_for_update()`，禁止先查后改的无锁更新。
2. 涉及多账户资金操作（如创作者分成、用户转账）时，**强制按 `sorted(user_ids)` 升序加锁**，消除 AB-BA 死锁：

```python
async def lock_wallets_in_order(
    db: AsyncSession,
    user_ids: Sequence[UUID],
) -> dict[UUID, Wallet]:
    """按 user_id 升序加悲观行锁，杜绝跨账户并发死锁。"""
    ordered_ids = sorted(set(user_ids))
    stmt = (
        select(Wallet)
        .where(Wallet.user_id.in_(ordered_ids))
        .order_by(Wallet.user_id.asc())
        .with_for_update()
    )
    rows = (await db.execute(stmt)).scalars().all()
    return {row.user_id: row for row in rows}
```

3. 所有外部资金写请求必须校验 `Idempotency-Key`；扣费后余额严禁为负，且必须在同一事务内写入只追加资金流水账本。

---

## 四、 安全认证、加密与防御红线

1. **双端独立 `PyJWT` 校验**：
   * C 端认证依赖绑定 `JWT_CLIENT_SECRET` 与 `audience="spikeai:client"`；
   * Admin 端认证依赖绑定 `JWT_ADMIN_SECRET` 与 `audience="spikeai:admin"`；
   * 显式锁定 `algorithms=["HS256"]`，同时核对 `token_version` 与 Redis 吊销名单；禁止引入已废弃的 `python-jose`。
2. **`MultiFernet` 密钥加密**：
   * 所有外部模型渠道 API Key 统一经 `cryptography.fernet.MultiFernet`（配置项 `SPIKEAI_FERNET_KEYS`）加密落库；
   * 接口响应仅返回脱敏掩码，日志严禁打印明文密钥与 Token。
3. **SSRF `network_guard` 与异步不阻塞**：
   * 任意受控外呼或模型渠道 `base_url` 探活前必须经 `network_guard` 校验阻断私网/回环/云元数据段并防范重定向绕过；
   * `async def` 中严禁同步阻塞 I/O（`requests`、`time.sleep`、阻塞大图编解码需用 `asyncio.to_thread`）；
   * 严禁空 `except:` 或吞错返回伪成功默认值；资源句柄（`httpx` 流、MinIO 响应流）必须在 `finally` / `async with` 中确保关闭。
