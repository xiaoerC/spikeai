# SpikeAI v2 数据库设计与现态数据字典

> **Owner**: Backend & Data Architecture · **Status**: Active · **相关决策**: [ADR-0001](../adr/0001-单轨Alembic与双账号审计隔离.md) · [ADR-0003](../adr/0003-三段短事务SSE与CSO资金行锁账本.md) · [ADR-0005](../adr/0005-单轨世界书pgvector与CSP安全沙箱.md)

---

## 一、 当前数据库现态声明

* **当前 Alembic 单轨迁移范围**：`0001–0001`（`backend/migrations/versions/0001_initial_auth_wallet_rbac_audit.py`）。
* **现态已落盘核心表**：**11 张核心表**（另含 `admin_user_roles` 与 `admin_role_permissions` 两张多对多关联表），覆盖 C 端认证、资料、双币 CSO 资金账本、每日签到、双端 Refresh Token 家族、动态 RBAC 与不可篡改审计日志。
* **双账号权限隔离**：迁移由 `POSTGRES_MIGRATION_USER` 执行并在脚本末尾收回运行时账号 `POSTGRES_APP_USER` 对 `audit_logs` 与 `wallet_transactions` 的 `UPDATE / DELETE / TRUNCATE / REFERENCES / TRIGGER` 权限，仅保留 `SELECT, INSERT`。
* **单真源约束**：本文档受 `scripts/doc_governance_check.py`（D1）与 ORM AST 强绑定校验。

---

## 二、 现态已落盘 11 张核心表字典

| 表名 | 用途 | 核心字段与索引约束 |
| :--- | :--- | :--- |
| `users` | C 端用户认证主表 | `id`, `email`, `hashed_password`, `status`, `token_version`, `invite_code`, `invited_by_id`, `created_at`, `updated_at` |
| `user_profiles` | C 端用户资料与成长等级 | `user_id`, `username`, `is_custom_username`, `avatar_url`, `bio`, `vip_level`, `player_level`, `player_xp`, `creator_level`, `creator_xp`, `badges`, `created_at`, `updated_at` |
| `user_wallets` | CSO 双币非负余额钱包（行级悲观锁） | `user_id`, `star_coins`, `moon_gems`, `version`, `created_at`, `updated_at` |
| `wallet_transactions` | 不可变只追加资金流水账本（防重放冲正部分唯一索引 `uq_wallet_tx_refund_once`） | `id`, `user_id`, `tx_type`, `currency`, `amount`, `balance_after`, `idempotency_key`, `related_tx_id`, `counterparty_user_id`, `reference_type`, `reference_id`, `description`, `metadata_json`, `created_at` |
| `daily_checkins` | 每日签到唯一记录（联合唯一约束 `uq_daily_checkins_user_date`） | `id`, `user_id`, `checkin_date`, `reward_star_coins`, `consecutive_days`, `transaction_id`, `created_at` |
| `refresh_tokens` | 双端 Refresh Token 家族与轮换吊销表 | `id`, `subject_id`, `audience`, `family_id`, `token_hash`, `expires_at`, `revoked_at`, `replaced_by_id`, `ip_address`, `user_agent`, `created_at` |
| `admin_departments` | 后台多级组织部门树 | `id`, `name`, `code`, `parent_id`, `sort_order`, `status`, `created_at`, `updated_at` |
| `admin_permissions` | 后台菜单/按钮/API 细粒度权限树 | `id`, `code`, `name`, `resource_type`, `parent_id`, `route_path`, `sort_order`, `status`, `created_at`, `updated_at` |
| `admin_roles` | 后台动态 RBAC 角色 | `id`, `code`, `name`, `description`, `is_system`, `status`, `created_at`, `updated_at` |
| `admin_users` | 后台管理员账号主表（与 C 端物理隔离） | `id`, `username`, `email`, `hashed_password`, `display_name`, `avatar_url`, `department_id`, `is_super_admin`, `status`, `token_version`, `last_login_at`, `created_at`, `updated_at` |
| `audit_logs` | 全站不可篡改只追加操作审计日志 | `id`, `actor_type`, `actor_id`, `actor_name`, `action`, `resource_type`, `resource_id`, `request_id`, `ip_address`, `user_agent`, `status`, `detail_json`, `created_at` |

### 多对多关联表

* `admin_user_roles`：复合主键 `(admin_user_id, admin_role_id)`，级联外键关联 `admin_users.id` 与 `admin_roles.id`。
* `admin_role_permissions`：复合主键 `(admin_role_id, admin_permission_id)`，级联外键关联 `admin_roles.id` 与 `admin_permissions.id`。

---

## 三、 核心实体关系概览 (ER)

```mermaid
erDiagram
    users ||--|| user_profiles : "1:1 资料"
    users ||--|| user_wallets : "1:1 钱包"
    users ||--o{ wallet_transactions : "1:N 不可变流水"
    users ||--o{ daily_checkins : "1:N 唯一日签"
    wallet_transactions ||--o| daily_checkins : "关联入账"
    wallet_transactions ||--o{ wallet_transactions : "related_tx_id 冲正/结算"
    admin_departments ||--o{ admin_users : "1:N 隶属"
    admin_users }o--o{ admin_roles : "admin_user_roles"
    admin_roles }o--o{ admin_permissions : "admin_role_permissions"
```

---

## 四、 强制数据库治理与后续演进约束

1. **主键与时间规范**：核心实体统一使用 `UUID` 主键与 UTC `TIMESTAMP WITH TIME ZONE`（`DateTime(timezone=True)`）；所有外键配备前导索引。
2. **CSO 资金安全不变量**：余额字段统一使用 `BIGINT` + `CHECK (... >= 0)`；跨账户转账/打赏强制按 `user_id` 升序加 `SELECT ... FOR UPDATE` 行锁；所有写账接口强制校验 `Idempotency-Key` 唯一键。
3. **只追加表引擎级防篡改**：`audit_logs` 与 `wallet_transactions` 仅允许 `POSTGRES_APP_USER` 执行 `SELECT, INSERT`，任何应用层 `UPDATE / DELETE` 均由 PostgreSQL 权限引擎直接阻断。
4. **后续阶段增量迁移规划**：
   * **Phase 2（迁移 `0002`）**：角色卡与 SillyTavern 资产元数据、对话会话与 DAG 剧情树节点、主控 38 变量与叙梦 6-Tab 状态机、单轨世界书（`pgvector` HNSW）、Mod 矩阵、酒馆预设与 `MultiFernet` 加密 LLM 渠道表。
