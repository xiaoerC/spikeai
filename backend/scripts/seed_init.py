"""SpikeAI v2 幂等种子数据初始化入口。

执行 PostgreSQL 与 Redis 异步连通性自检, 并在数据库就绪时幂等初始化后台根部门
(``HQ`` / 总控中心)、全套菜单与按钮/API 权限树、内置系统角色 (``super_admin`` /
``ops_auditor``) 以及超级管理员账号 ``superadmin``。

Usage:
    cd backend
    uv run python scripts/seed_init.py
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets
import string
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402
from sqlalchemy.orm import selectinload  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.core.database import dispose_engine, get_session_factory, ping_database  # noqa: E402
from app.core.redis import close_redis_client, ping_redis  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models.admin import (  # noqa: E402
    AdminDepartment,
    AdminPermission,
    AdminRole,
    AdminUser,
)
from app.schemas.admin_auth import validate_admin_password_strength  # noqa: E402

logger = logging.getLogger("spikeai.seed_init")


@dataclass(frozen=True, slots=True)
class PermissionSeedSpec:
    """单个权限节点种子定义。"""

    code: str
    name: str
    resource_type: str
    parent_code: str | None = None
    route_path: str = ""
    sort_order: int = 0


INITIAL_PERMISSION_SPECS: tuple[PermissionSeedSpec, ...] = (
    # 仪表盘总览
    PermissionSeedSpec("admin:dashboard", "仪表盘总览", "menu", None, "/dashboard", 10),
    PermissionSeedSpec("admin:dashboard:read", "查看运营总览", "api", "admin:dashboard", "", 11),
    # 组织架构与动态 RBAC
    PermissionSeedSpec("admin:rbac", "组织与权限", "menu", None, "/rbac", 20),
    PermissionSeedSpec(
        "admin:rbac:departments",
        "部门管理",
        "menu",
        "admin:rbac",
        "/rbac/departments",
        21,
    ),
    PermissionSeedSpec(
        "admin:rbac:department:read",
        "查看部门树",
        "api",
        "admin:rbac:departments",
        "",
        211,
    ),
    PermissionSeedSpec(
        "admin:rbac:department:write",
        "维护部门",
        "button",
        "admin:rbac:departments",
        "",
        212,
    ),
    PermissionSeedSpec("admin:rbac:roles", "角色管理", "menu", "admin:rbac", "/rbac/roles", 22),
    PermissionSeedSpec("admin:rbac:role:read", "查看角色列表", "api", "admin:rbac:roles", "", 221),
    PermissionSeedSpec(
        "admin:rbac:role:write",
        "维护角色与授权",
        "button",
        "admin:rbac:roles",
        "",
        222,
    ),
    PermissionSeedSpec(
        "admin:rbac:permissions",
        "权限目录",
        "menu",
        "admin:rbac",
        "/rbac/permissions",
        23,
    ),
    PermissionSeedSpec(
        "admin:rbac:permission:read",
        "查看权限树",
        "api",
        "admin:rbac:permissions",
        "",
        231,
    ),
    PermissionSeedSpec("admin:rbac:users", "管理员账号", "menu", "admin:rbac", "/rbac/users", 24),
    PermissionSeedSpec(
        "admin:rbac:user:read",
        "查看管理员列表",
        "api",
        "admin:rbac:users",
        "",
        241,
    ),
    PermissionSeedSpec(
        "admin:rbac:user:write",
        "维护管理员与重置密码",
        "button",
        "admin:rbac:users",
        "",
        242,
    ),
    # 财务与账本
    PermissionSeedSpec("admin:finance", "财务与账本", "menu", None, "/finance", 30),
    PermissionSeedSpec("admin:finance:read", "查看资金流水", "api", "admin:finance", "", 31),
    PermissionSeedSpec("admin:finance:adjust", "人工资金调账", "button", "admin:finance", "", 32),
    PermissionSeedSpec("admin:finance:refund", "单据反向冲正", "button", "admin:finance", "", 33),
    # 不可篡改安全审计
    PermissionSeedSpec("admin:audit", "安全审计", "menu", None, "/audit", 40),
    PermissionSeedSpec("admin:audit:read", "查询审计日志", "api", "admin:audit", "", 41),
    # C 端用户治理
    PermissionSeedSpec("admin:user", "用户治理", "menu", None, "/users", 50),
    PermissionSeedSpec("admin:user:read", "查看 C 端用户", "api", "admin:user", "", 51),
    PermissionSeedSpec("admin:user:write", "维护 C 端用户状态", "button", "admin:user", "", 52),
    # 角色卡审核
    PermissionSeedSpec("admin:character", "角色卡审核", "menu", None, "/characters", 60),
    PermissionSeedSpec("admin:character:read", "查看角色卡列表", "api", "admin:character", "", 61),
    PermissionSeedSpec(
        "admin:character:review",
        "审核与上下架角色卡",
        "button",
        "admin:character",
        "",
        62,
    ),
    # 模型渠道加密治理
    PermissionSeedSpec("admin:llm", "模型渠道治理", "menu", None, "/llm", 70),
    PermissionSeedSpec("admin:llm:read", "查看模型渠道", "api", "admin:llm", "", 71),
    PermissionSeedSpec("admin:llm:write", "维护渠道与轮换密钥", "button", "admin:llm", "", 72),
    # 酒馆与世界书内容风控
    PermissionSeedSpec("admin:tavern", "酒馆与世界书", "menu", None, "/tavern", 80),
    PermissionSeedSpec("admin:tavern:read", "查看酒馆与世界书", "api", "admin:tavern", "", 81),
    PermissionSeedSpec("admin:tavern:write", "维护酒馆与世界书", "button", "admin:tavern", "", 82),
    # 对话与分支运维
    PermissionSeedSpec("admin:chat", "对话与分支运维", "menu", None, "/chats", 90),
    PermissionSeedSpec("admin:chat:read", "查看对话与分支记录", "api", "admin:chat", "", 91),
)

OPS_AUDITOR_PERMISSION_CODES: frozenset[str] = frozenset(
    {
        "admin:dashboard",
        "admin:dashboard:read",
        "admin:rbac",
        "admin:rbac:departments",
        "admin:rbac:department:read",
        "admin:rbac:roles",
        "admin:rbac:role:read",
        "admin:rbac:permissions",
        "admin:rbac:permission:read",
        "admin:rbac:users",
        "admin:rbac:user:read",
        "admin:finance",
        "admin:finance:read",
        "admin:audit",
        "admin:audit:read",
        "admin:user",
        "admin:user:read",
        "admin:character",
        "admin:character:read",
        "admin:llm",
        "admin:llm:read",
        "admin:tavern",
        "admin:tavern:read",
        "admin:chat",
        "admin:chat:read",
    }
)


@dataclass(slots=True)
class DependencyCheckResult:
    """单个基础设施依赖的连通性自检结果。"""

    ok: bool
    detail: str


@dataclass(slots=True)
class SeedInitSummary:
    """幂等种子初始化执行摘要。"""

    service: str
    version: str
    env: str
    executed_at: str
    postgres: DependencyCheckResult
    redis: DependencyCheckResult
    seed_tasks_executed: list[str]
    ready: bool


def _generate_strong_bootstrap_password() -> str:
    """生成同时包含大小写字母、数字与 URL 安全随机熵的开发态初始密码。"""
    token = secrets.token_urlsafe(16)
    digit = secrets.choice(string.digits)
    upper = secrets.choice(string.ascii_uppercase)
    lower = secrets.choice(string.ascii_lowercase)
    return f"{upper}{lower}{digit}{token}"


def _resolve_superadmin_password(app_env: str) -> tuple[str, bool]:
    """从环境变量读取初始超管密码; 生产环境缺失必须失败, 开发环境自动生成强密码。"""
    configured = os.environ.get("SEED_SUPERADMIN_PASSWORD", "").strip()
    if configured:
        validate_admin_password_strength(configured)
        return configured, False
    if app_env == "production":
        msg = "生产环境必须配置强环境变量 SEED_SUPERADMIN_PASSWORD 才能初始化 superadmin"
        raise RuntimeError(msg)
    return _generate_strong_bootstrap_password(), True


async def _seed_root_department(db: AsyncSession) -> AdminDepartment:
    """幂等初始化总控中心根部门 (HQ)。"""
    dept = (
        await db.execute(select(AdminDepartment).where(AdminDepartment.code == "HQ"))
    ).scalar_one_or_none()
    if dept is None:
        dept = AdminDepartment(
            code="HQ",
            name="总控中心",
            parent_id=None,
            sort_order=0,
            status="active",
        )
        db.add(dept)
        await db.flush()
    return dept


async def _seed_permissions(db: AsyncSession) -> dict[str, AdminPermission]:
    """幂等初始化全套后台菜单与按钮/API 权限树。"""
    existing_rows = list((await db.execute(select(AdminPermission))).scalars().all())
    by_code: dict[str, AdminPermission] = {row.code: row for row in existing_rows}

    for spec in INITIAL_PERMISSION_SPECS:
        parent = by_code.get(spec.parent_code) if spec.parent_code else None
        parent_id = parent.id if parent is not None else None
        perm = by_code.get(spec.code)
        if perm is None:
            perm = AdminPermission(
                code=spec.code,
                name=spec.name,
                resource_type=spec.resource_type,
                parent_id=parent_id,
                route_path=spec.route_path,
                sort_order=spec.sort_order,
                status="active",
            )
            db.add(perm)
            await db.flush()
            by_code[spec.code] = perm
        else:
            perm.name = spec.name
            perm.resource_type = spec.resource_type
            perm.parent_id = parent_id
            perm.route_path = spec.route_path
            perm.sort_order = spec.sort_order
    return by_code


async def _seed_system_roles(
    db: AsyncSession,
    perm_by_code: dict[str, AdminPermission],
) -> tuple[AdminRole, AdminRole]:
    """幂等初始化 super_admin 与 ops_auditor 两个系统内置角色。"""
    roles_stmt = (
        select(AdminRole)
        .where(AdminRole.code.in_(["super_admin", "ops_auditor"]))
        .options(selectinload(AdminRole.permissions))
    )
    existing = {row.code: row for row in (await db.execute(roles_stmt)).scalars().all()}

    all_perms = list(perm_by_code.values())
    auditor_perms = [
        perm_by_code[code] for code in sorted(OPS_AUDITOR_PERMISSION_CODES) if code in perm_by_code
    ]

    super_role = existing.get("super_admin")
    if super_role is None:
        super_role = AdminRole(
            code="super_admin",
            name="超级管理员",
            description="系统内置全量管理权限角色",
            is_system=True,
            status="active",
            permissions=all_perms,
        )
        db.add(super_role)
    else:
        super_role.is_system = True
        super_role.status = "active"
        super_role.permissions = all_perms

    auditor_role = existing.get("ops_auditor")
    if auditor_role is None:
        auditor_role = AdminRole(
            code="ops_auditor",
            name="安全审计员",
            description="系统内置只读安全审计与财务核查角色",
            is_system=True,
            status="active",
            permissions=auditor_perms,
        )
        db.add(auditor_role)
    else:
        auditor_role.is_system = True
        auditor_role.permissions = auditor_perms

    await db.flush()
    return super_role, auditor_role


async def _seed_superadmin_user(
    db: AsyncSession,
    *,
    hq_dept: AdminDepartment,
    super_role: AdminRole,
    app_env: str,
) -> bool:
    """幂等初始化默认超级管理员账号 superadmin; 返回是否本次新创建。"""
    stmt = (
        select(AdminUser)
        .where(AdminUser.username == "superadmin")
        .options(selectinload(AdminUser.roles))
    )
    admin = (await db.execute(stmt)).scalar_one_or_none()
    if admin is not None:
        admin.is_super_admin = True
        if admin.department_id is None:
            admin.department_id = hq_dept.id
        if all(role.id != super_role.id for role in admin.roles):
            admin.roles.append(super_role)
        await db.flush()
        return False

    raw_password, was_generated = _resolve_superadmin_password(app_env)
    hashed = await hash_password(raw_password)
    email = os.environ.get("SEED_SUPERADMIN_EMAIL", "superadmin@spikeai.dev").strip()

    admin = AdminUser(
        username="superadmin",
        email=email,
        hashed_password=hashed,
        display_name="系统超级管理员",
        department_id=hq_dept.id,
        is_super_admin=True,
        status="active",
        roles=[super_role],
    )
    db.add(admin)
    await db.flush()

    if was_generated:
        sys.stderr.write(
            "[seed_init] 首次初始化 superadmin (仅本次输出, 请立即修改密码): "
            f"username=superadmin password={raw_password}\n"
        )
    return True


async def seed_admin_rbac(db: AsyncSession, *, app_env: str) -> list[str]:
    """在既有事务会话内幂等初始化部门、权限树、内置角色与 superadmin 账号。"""
    hq_dept = await _seed_root_department(db)
    perm_by_code = await _seed_permissions(db)
    super_role, _auditor_role = await _seed_system_roles(db, perm_by_code)
    created_superadmin = await _seed_superadmin_user(
        db,
        hq_dept=hq_dept,
        super_role=super_role,
        app_env=app_env,
    )
    return [
        "department:HQ",
        f"permissions:{len(perm_by_code)}",
        "roles:super_admin,ops_auditor",
        "admin:superadmin:created" if created_superadmin else "admin:superadmin:exists",
    ]


async def _check_postgres() -> DependencyCheckResult:
    """探测 PostgreSQL 异步连接可用性。"""
    try:
        await ping_database()
        return DependencyCheckResult(ok=True, detail="SELECT 1 succeeded")
    except Exception as exc:
        logger.error("PostgreSQL 连通性自检失败: %s", exc)
        return DependencyCheckResult(ok=False, detail=f"{type(exc).__name__}: {exc}")


async def _check_redis() -> DependencyCheckResult:
    """探测 Redis 异步连接可用性。"""
    try:
        pong = await ping_redis()
        if not pong:
            return DependencyCheckResult(ok=False, detail="Redis PING returned falsy response")
        return DependencyCheckResult(ok=True, detail="PING succeeded")
    except Exception as exc:
        logger.error("Redis 连通性自检失败: %s", exc)
        return DependencyCheckResult(ok=False, detail=f"{type(exc).__name__}: {exc}")


async def run_seed_init() -> SeedInitSummary:
    """执行底座连通性自检与幂等种子初始化流程, 结束时优雅释放连接池。"""
    settings = get_settings()
    try:
        pg_result, redis_result = await asyncio.gather(
            _check_postgres(),
            _check_redis(),
        )
        seed_tasks: list[str] = []
        seed_ok = True

        if pg_result.ok:
            session_factory = get_session_factory()
            async with session_factory() as db, db.begin():
                seed_tasks = await seed_admin_rbac(db, app_env=settings.APP_ENV)

        all_ready = pg_result.ok and redis_result.ok and seed_ok
        return SeedInitSummary(
            service=settings.APP_NAME,
            version=settings.APP_VERSION,
            env=settings.APP_ENV,
            executed_at=datetime.now(UTC).isoformat(),
            postgres=pg_result,
            redis=redis_result,
            seed_tasks_executed=seed_tasks,
            ready=all_ready,
        )
    finally:
        await dispose_engine()
        await close_redis_client()


def main() -> int:
    """命令行入口: 打印 JSON 初始化摘要并返回退出码。"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    summary = asyncio.run(run_seed_init())
    sys.stdout.write(f"{json.dumps(asdict(summary), ensure_ascii=False, indent=2)}\n")
    return 0 if summary.ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
