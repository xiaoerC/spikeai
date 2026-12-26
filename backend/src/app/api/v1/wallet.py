"""C 端 CSO 双币钱包余额、不可变流水、每日签到与打赏 REST API 路由。

所有写资金端点强制校验 ``Idempotency-Key`` 请求头 (缺失或过短统一返回 HTTP 400)。

Usage:
    from app.api.v1.wallet import router as wallet_router
"""

from __future__ import annotations

from typing import Annotated, Final

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import extract_request_id
from app.core.database import get_async_db
from app.core.errors import BadRequestException
from app.core.response import ApiResponse, PaginatedData, ok
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.wallet import (
    CurrencyType,
    DailyCheckinData,
    TransferTipData,
    TransferTipRequest,
    WalletBalanceData,
    WalletTransactionData,
)
from app.services.wallet_service import WalletService

router = APIRouter(prefix="/wallet", tags=["wallet"])

_MIN_HEADER_IDEM_LEN: Final[int] = 8
_MAX_HEADER_IDEM_LEN: Final[int] = 112


def _request_id(request: Request) -> str | None:
    """提取请求链路追踪 ID, 空值归一为 None。"""
    rid = extract_request_id(request)
    return rid or None


def require_idempotency_key(
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> str:
    """FastAPI 依赖: 强制读取并校验写资金请求的 ``Idempotency-Key`` 请求头。"""
    if idempotency_key is None:
        raise BadRequestException("写资金请求必须携带 Idempotency-Key 请求头")
    cleaned = idempotency_key.strip()
    if len(cleaned) < _MIN_HEADER_IDEM_LEN or len(cleaned) > _MAX_HEADER_IDEM_LEN:
        raise BadRequestException(
            f"Idempotency-Key 长度必须在 {_MIN_HEADER_IDEM_LEN} 至 "
            f"{_MAX_HEADER_IDEM_LEN} 字符之间",
        )
    if not cleaned.isascii() or not cleaned.isprintable():
        raise BadRequestException("Idempotency-Key 仅允许可见 ASCII 字符")
    return cleaned


@router.get(
    "/balance",
    response_model=ApiResponse[WalletBalanceData],
    summary="查询当前用户双币余额与签到状态",
)
async def get_wallet_balance(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> ApiResponse[WalletBalanceData]:
    """返回当前用户星元/月华余额以及当日 UTC 签到状态。"""
    data = await WalletService.get_balance(db, current_user.id)
    return ok(data=data, request_id=_request_id(request))


@router.get(
    "/transactions",
    response_model=ApiResponse[PaginatedData[WalletTransactionData]],
    summary="分页查询不可变资金流水账本",
)
async def list_wallet_transactions(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
    page: Annotated[int, Query(ge=1, description="页码 (从 1 开始)")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="单页条数 (1-100)")] = 20,
    currency: Annotated[CurrencyType | None, Query(description="按币种筛选 (star/moon)")] = None,
    tx_type: Annotated[str | None, Query(max_length=32, description="按流水类型筛选")] = None,
) -> ApiResponse[PaginatedData[WalletTransactionData]]:
    """分页返回当前用户的只追加不可变资金流水记录。"""
    data = await WalletService.list_transactions(
        db,
        current_user.id,
        page=page,
        page_size=page_size,
        currency=currency,
        tx_type=tx_type,
    )
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "/checkin",
    response_model=ApiResponse[DailyCheckinData],
    summary="每日签到领取星元奖励",
)
async def daily_checkin(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
    idempotency_key: Annotated[str, Depends(require_idempotency_key)],
) -> ApiResponse[DailyCheckinData]:
    """执行每日签到 (连续满 7 天额外 +50 星元), 强制 Idempotency-Key 幂等保护。"""
    data = await WalletService.claim_daily_checkin(
        db,
        user_id=current_user.id,
        idempotency_key=idempotency_key,
    )
    return ok(data=data, message="签到成功", request_id=_request_id(request))


@router.post(
    "/tip",
    response_model=ApiResponse[TransferTipData],
    summary="向创作者/用户发起双币打赏",
)
async def transfer_tip(
    request: Request,
    payload: TransferTipRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_async_db)],
    idempotency_key: Annotated[str, Depends(require_idempotency_key)],
) -> ApiResponse[TransferTipData]:
    """最低 10 币起赏, 升序双锁防死锁, 90% 归受赏方、10% 平台分成并记录双边流水。"""
    data = await WalletService.transfer_tip(
        db,
        sender_id=current_user.id,
        request=payload,
        idempotency_key=idempotency_key,
    )
    return ok(data=data, message="打赏成功", request_id=_request_id(request))


__all__ = ["require_idempotency_key", "router"]
