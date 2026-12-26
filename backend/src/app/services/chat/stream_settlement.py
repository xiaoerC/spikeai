"""三段短事务 SSE Stage 3 独立短事务落盘、状态机同步与钱包清算/退款服务。

在 Stage 2 零数据库连接推流结束后开启全新短事务:
- 成功或中止路径: 落盘最终正文与思考链、推进分支 head、更新会话/角色指标、
  原子合并 6-Tab 叙事增量并调用 ``WalletService.settle_chat_freeze`` 按实耗退差;
- 异常或断连路径: 标记助手消息失败并调用 ``WalletService.refund_chat_freeze`` 全额原路退款。

Usage:
    from app.services.chat.stream_settlement import (
        refund_stage3_failure,
        settle_stage3_success,
    )
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.character import CharacterMetrics
from app.models.chat import ChatMessage, ChatNarrativeState, ChatSession, StoryBranch
from app.models.user import UserWallet
from app.schemas.chat import CurrencyType
from app.services.chat.narrative_engine import merge_narrative_delta
from app.services.chat.stream_protocol import StreamPreparedContext
from app.services.wallet_service import WalletService


def build_stage1_messages(
    *,
    session_id: uuid.UUID,
    branch_id: uuid.UUID,
    parent_message_id: uuid.UUID | None,
    user_content: str,
    model_key: str,
    currency: CurrencyType,
    run_id: str,
    context_trace: dict[str, Any],
    now: datetime,
) -> tuple[ChatMessage, ChatMessage]:
    """构造 Stage 1 用户消息与流式占位助手消息 ORM 实例。"""
    user_msg_id = uuid.uuid4()
    assistant_msg_id = uuid.uuid4()
    user_msg = ChatMessage(
        id=user_msg_id,
        session_id=session_id,
        branch_id=branch_id,
        parent_message_id=parent_message_id,
        role="user",
        content=user_content,
        thinking_content="",
        status="completed",
        finish_reason="stop",
        model_key="",
        input_tokens=0,
        output_tokens=0,
        charged_currency=currency,
        charged_amount=0,
        run_id=run_id,
        context_trace_json={},
        is_deleted=False,
        created_at=now,
        updated_at=now,
    )
    assistant_msg = ChatMessage(
        id=assistant_msg_id,
        session_id=session_id,
        branch_id=branch_id,
        parent_message_id=user_msg_id,
        role="assistant",
        content="",
        thinking_content="",
        status="streaming",
        finish_reason="",
        model_key=model_key,
        input_tokens=0,
        output_tokens=0,
        charged_currency=currency,
        charged_amount=0,
        run_id=run_id,
        context_trace_json=dict(context_trace),
        is_deleted=False,
        created_at=now,
        updated_at=now,
    )
    return user_msg, assistant_msg


async def settle_stage3_success(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    prepared: StreamPreparedContext,
    final_content: str,
    final_thinking: str,
    finish_reason: str,
    prompt_tokens: int,
    completion_tokens: int,
    charged_amount: int,
    narrative_deltas: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Stage 3 成功/中止短事务: 落盘消息、推进分支与状态机、退差结算并返回 ``done`` 载荷。"""
    now = datetime.now(UTC)
    refunded_amount = 0
    balance_star = 0
    balance_moon = 0
    applied_deltas = 0

    async with session_factory() as db, db.begin():
        msg_stmt = select(ChatMessage).where(ChatMessage.id == prepared.assistant_message_id)
        assistant_msg = (await db.execute(msg_stmt)).scalar_one_or_none()
        if assistant_msg is not None:
            assistant_msg.content = final_content
            assistant_msg.thinking_content = final_thinking
            assistant_msg.status = "aborted" if finish_reason == "aborted" else "completed"
            assistant_msg.finish_reason = finish_reason
            assistant_msg.input_tokens = prompt_tokens
            assistant_msg.output_tokens = completion_tokens
            assistant_msg.charged_currency = prepared.currency
            assistant_msg.charged_amount = charged_amount
            assistant_msg.updated_at = now

        br_stmt = select(StoryBranch).where(StoryBranch.id == prepared.branch_id)
        branch = (await db.execute(br_stmt)).scalar_one_or_none()
        if branch is not None:
            branch.head_message_id = prepared.assistant_message_id
            branch.updated_at = now

        sess_stmt = select(ChatSession).where(ChatSession.id == prepared.session_id)
        session = (await db.execute(sess_stmt)).scalar_one_or_none()
        if session is not None:
            session.message_count += 2
            session.last_message_at = now
            session.updated_at = now

        metrics_stmt = select(CharacterMetrics).where(
            CharacterMetrics.character_id == prepared.character_id
        )
        metrics = (await db.execute(metrics_stmt)).scalar_one_or_none()
        if metrics is not None:
            metrics.message_count += 1
            metrics.updated_at = now

        state_stmt = select(ChatNarrativeState).where(
            ChatNarrativeState.session_id == prepared.session_id
        )
        narrative_state = (await db.execute(state_stmt)).scalar_one_or_none()
        if narrative_state is not None:
            narrative_state.turn_count += 1
            narrative_state.branch_id = prepared.branch_id
            narrative_state.updated_at = now
            for patch in narrative_deltas:
                if merge_narrative_delta(narrative_state, patch, branch_id=prepared.branch_id):
                    applied_deltas += 1

        if assistant_msg is not None:
            assistant_msg.context_trace_json = {
                **prepared.context_trace,
                "narrative_deltas_applied": applied_deltas,
            }

        if prepared.freeze_tx_id is not None:
            refund_tx = await WalletService.settle_chat_freeze(
                db,
                prepared.freeze_tx_id,
                charged_amount,
                idempotency_key=f"chat:{prepared.idempotency_key}:settle",
            )
            if refund_tx is not None:
                refunded_amount = abs(refund_tx.amount)

        wallet_stmt = select(UserWallet).where(UserWallet.user_id == prepared.user_id)
        wallet = (await db.execute(wallet_stmt)).scalar_one_or_none()
        if wallet is not None:
            balance_star = wallet.star_coins
            balance_moon = wallet.moon_gems
        await db.flush()

    return {
        "assistant_message_id": str(prepared.assistant_message_id),
        "finish_reason": finish_reason,
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
        },
        "billing": {
            "charged_star_coins": charged_amount if prepared.currency == "star" else 0,
            "charged_moon_essence": charged_amount if prepared.currency == "moon" else 0,
            "refunded_star_coins": refunded_amount if prepared.currency == "star" else 0,
            "refunded_moon_essence": refunded_amount if prepared.currency == "moon" else 0,
            "balance_star_coins": balance_star,
            "balance_moon_essence": balance_moon,
        },
    }


async def refund_stage3_failure(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    prepared: StreamPreparedContext,
    reason: str,
) -> bool:
    """Stage 3 异常短事务: 标记助手消息失败并全额原路退还预冻结资金。"""
    refunded = False
    now = datetime.now(UTC)
    async with session_factory() as db, db.begin():
        msg_stmt = select(ChatMessage).where(ChatMessage.id == prepared.assistant_message_id)
        assistant_msg = (await db.execute(msg_stmt)).scalar_one_or_none()
        if assistant_msg is not None:
            assistant_msg.status = "failed"
            assistant_msg.finish_reason = "error"
            assistant_msg.updated_at = now
        if prepared.freeze_tx_id is not None:
            await WalletService.refund_chat_freeze(
                db,
                prepared.freeze_tx_id,
                idempotency_key=f"chat:{prepared.idempotency_key}:refund",
                reason=reason,
            )
            refunded = True
        await db.flush()
    return refunded


__all__ = [
    "build_stage1_messages",
    "refund_stage3_failure",
    "settle_stage3_success",
]
