"""管理后台财务治理路由 (`/api/v1/admin/finance/*`)。

覆盖资金流水多维分页检索、强制 ``Idempotency-Key`` 的人工调账以及防重复反向冲正。

Usage:
    from app.api.v1.admin.finance import router
"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_db
from app.core.response import ApiResponse, PaginatedData, ok
from app.core.security import RequirePermission
from app.models.admin import AdminUser
from app.schemas.admin_finance import (
    AdminFinanceAdjustRequest,
    AdminFinanceMutationOut,
    AdminFinanceRefundRequest,
    AdminWalletTransactionOut,
)
from app.services import admin_finance_service

router = APIRouter(prefix="/finance", tags=["admin-finance"])


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


@router.get(
    "/transactions",
    response_model=ApiResponse[PaginatedData[AdminWalletTransactionOut]],
    summary="分页查询全站资金流水账本",
)
async def list_finance_transactions(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    _operator: Annotated[AdminUser, Depends(RequirePermission("admin:finance:read"))],
    user_id: Annotated[uuid.UUID | None, Query()] = None,
    tx_type: Annotated[str | None, Query(max_length=32)] = None,
    currency: Annotated[Literal["star", "moon"] | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ApiResponse[PaginatedData[AdminWalletTransactionOut]]:
    """按用户、类型与币种多维分页检索全站资金流水。"""
    data = await admin_finance_service.list_finance_transactions(
        db,
        user_id=user_id,
        tx_type=tx_type,
        currency=currency,
        page=page,
        page_size=page_size,
    )
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "/adjust",
    response_model=ApiResponse[AdminFinanceMutationOut],
    summary="人工资金调账 (必须携带 Idempotency-Key)",
)
async def adjust_wallet(
    payload: AdminFinanceAdjustRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:finance:adjust"))],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> ApiResponse[AdminFinanceMutationOut]:
    """对目标用户钱包加悲观行锁调账并同事务记录不可变流水与审计日志。"""
    data = await admin_finance_service.adjust_user_wallet(
        db,
        operator=operator,
        payload=payload,
        idempotency_key=idempotency_key,
        request=request,
    )
    msg = "命中幂等重放, 返回既有调账结果" if data.idempotent_replay else "人工调账成功"
    return ok(data=data, message=msg, request_id=_request_id(request))


@router.post(
    "/refund",
    response_model=ApiResponse[AdminFinanceMutationOut],
    summary="单据反向冲正 (必须携带 Idempotency-Key, 防重复冲正)",
)
async def refund_transaction(
    payload: AdminFinanceRefundRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_async_db)],
    operator: Annotated[AdminUser, Depends(RequirePermission("admin:finance:refund"))],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> ApiResponse[AdminFinanceMutationOut]:
    """对指定资金流水执行一次性反向冲正并记录不可篡改审计日志。"""
    data = await admin_finance_service.refund_wallet_transaction(
        db,
        operator=operator,
        payload=payload,
        idempotency_key=idempotency_key,
        request=request,
    )
    msg = "命中幂等重放, 返回既有冲正结果" if data.idempotent_replay else "反向冲正成功"
    return ok(data=data, message=msg, request_id=_request_id(request))


__all__ = ["router"]
