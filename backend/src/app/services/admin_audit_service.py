"""管理后台不可篡改审计日志只读查询服务。

仅暴露分页检索能力, 严禁提供任何修改或删除审计记录的写操作接口。

Usage:
    from app.services.admin_audit_service import list_audit_logs
"""

from __future__ import annotations

import uuid

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.response import PaginatedData
from app.models.admin import AuditLog
from app.schemas.admin_audit import AuditLogOut


def _apply_audit_filters(
    stmt: Select[tuple[AuditLog]],
    *,
    actor_type: str | None = None,
    actor_id: uuid.UUID | None = None,
    action: str | None = None,
    resource_type: str | None = None,
    status: str | None = None,
    request_id: str | None = None,
) -> Select[tuple[AuditLog]]:
    """按多维查询条件组合审计日志过滤子句。"""
    if actor_type:
        stmt = stmt.where(AuditLog.actor_type == actor_type.strip())
    if actor_id is not None:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    if action:
        stmt = stmt.where(AuditLog.action == action.strip())
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type.strip())
    if status:
        stmt = stmt.where(AuditLog.status == status.strip())
    if request_id:
        stmt = stmt.where(AuditLog.request_id == request_id.strip())
    return stmt


async def list_audit_logs(
    db: AsyncSession,
    *,
    actor_type: str | None = None,
    actor_id: uuid.UUID | None = None,
    action: str | None = None,
    resource_type: str | None = None,
    status: str | None = None,
    request_id: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedData[AuditLogOut]:
    """多维分页查询全站不可篡改审计日志 (按创建时间倒序)。"""
    base_stmt = _apply_audit_filters(
        select(AuditLog),
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        status=status,
        request_id=request_id,
    )

    count_stmt = select(func.count()).select_from(base_stmt.subquery())
    total = int((await db.execute(count_stmt)).scalar_one())

    offset = (page - 1) * page_size
    rows_stmt = (
        base_stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset(offset)
        .limit(page_size)
    )
    rows = list((await db.execute(rows_stmt)).scalars().all())
    items = [AuditLogOut.model_validate(row) for row in rows]

    return PaginatedData[AuditLogOut](
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        has_more=(offset + len(items)) < total,
    )


__all__ = ["list_audit_logs"]
