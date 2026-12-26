# SpikeAI v2 数据库设计与现态数据字典

> **Owner**: Backend & Data Architecture · **Status**: Active · **相关决策**: [ADR-0001](../adr/0001-单轨Alembic与双账号审计隔离.md) · [ADR-0003](../adr/0003-三段短事务SSE与CSO资金行锁账本.md) · [ADR-0005](../adr/0005-单轨世界书pgvector与CSP安全沙箱.md)

---

## 一、 当前数据库现态声明

* **当前 Alembic 单轨迁移范围**：`0001–0002`（`0001_initial_auth_wallet_rbac_audit.py`、`0002_narrative_and_content_tables.py`）。
* **现态已落盘核心表**：**29 张核心表**（另含 `admin_user_roles` 与 `admin_role_permissions` 两张多对多关联表），完整覆盖双端认证、CSO 双币资金账本、动态 RBAC、不可篡改审计、角色卡与互动生态、单轨 `pgvector` 世界书、Mod 付费激活矩阵、酒馆持久化预设、多协议加密 LLM 渠道及 DAG 对话状态机。
* **双账号权限隔离**：迁移由 `POSTGRES_MIGRATION_USER` 执行并在脚本末尾收回运行时账号 `POSTGRES_APP_USER` 对 `audit_logs` 与 `wallet_transactions` 的 `UPDATE / DELETE / TRUNCATE / REFERENCES / TRIGGER` 权限，仅保留 `SELECT, INSERT`；其余常规业务表授予 `SELECT, INSERT, UPDATE, DELETE`。
* **单真源约束**：本文档受 `scripts/doc_governance_check.py`（D1）与 ORM AST 强绑定校验。

---

## 二、 现态已落盘 29 张核心表字典

### 1. 身份认证、CSO 资金账本、RBAC 与审计域（迁移 `0001`）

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

### 2. 角色卡与社区互动域（迁移 `0002`）

| 表名 | 用途 | 核心字段与索引约束 |
| :--- | :--- | :--- |
| `characters` | 角色卡主表（兼容 SillyTavern V2/V3 规范与审核状态机） | `id`, `creator_id`, `name`, `tagline`, `category`, `avatar_url`, `banner_url`, `description`, `personality`, `scenario`, `first_message`, `alternate_greetings`, `example_dialogues`, `system_prompt`, `post_history_instructions`, `creator_notes`, `prologue_html`, `tags`, `extensions`, `character_version`, `spec_version`, `is_nsfw`, `status`, `review_note`, `published_at`, `source_card_sha256`, `created_at`, `updated_at` |
| `character_metrics` | 角色卡聚合统计指标与热度分表（1:1 拆分降写竞争） | `character_id`, `view_count`, `chat_count`, `message_count`, `like_count`, `favorite_count`, `comment_count`, `rating_count`, `rating_sum`, `tip_total_coins`, `hot_score`, `created_at`, `updated_at` |
| `character_interactions` | 用户与角色卡点赞/收藏/评分唯一互动状态表 | `id`, `user_id`, `character_id`, `is_liked`, `is_favorited`, `rating`, `created_at`, `updated_at` |
| `character_comments` | 角色卡评论与楼中楼回复表 | `id`, `character_id`, `user_id`, `parent_id`, `content`, `is_deleted`, `created_at`, `updated_at` |
| `character_follows` | 创作者真实关注关系表（禁止自关注约束） | `id`, `follower_id`, `creator_id`, `created_at` |

### 3. 单轨世界书、Mod 矩阵、酒馆与多协议加密 LLM 域（迁移 `0002`）

| 表名 | 用途 | 核心字段与索引约束 |
| :--- | :--- | :--- |
| `world_books` | 单轨世界书主表（承载独立与角色卡内嵌世界书） | `id`, `owner_user_id`, `character_id`, `name`, `description`, `is_public`, `scan_depth`, `token_budget`, `recursive_scan`, `max_recursion_depth`, `version`, `created_at`, `updated_at` |
| `world_book_entries` | 世界书词条表（含 1536 维 `pgvector` HNSW 余弦向量索引） | `id`, `world_book_id`, `title`, `keys`, `secondary_keys`, `selective`, `selective_logic`, `content`, `content_digest`, `constant`, `enabled`, `insertion_order`, `position`, `depth`, `token_count`, `embedding`, `created_at`, `updated_at` |
| `mod_items` | 叙事 Mod 模组定义表（多锚点补丁与受控正则） | `id`, `creator_id`, `name`, `summary`, `description`, `category`, `icon_url`, `price_currency`, `price_amount`, `prompt_patches_json`, `regex_rules_json`, `default_variables_json`, `version`, `status`, `install_count`, `created_at`, `updated_at` |
| `user_mod_purchases` | 付费 Mod 购买凭证表（激活鉴权与防重扣依据） | `id`, `user_id`, `mod_id`, `currency`, `amount_paid`, `transaction_id`, `created_at` |
| `user_active_mods` | 用户激活 Mod 优先级矩阵配置表 | `id`, `user_id`, `mod_id`, `priority_order`, `is_active`, `config_json`, `created_at`, `updated_at` |
| `tavern_presets` | 酒馆模块化提示词、采样参数与安全正则预设持久化表 | `id`, `scope`, `owner_user_id`, `name`, `description`, `is_default`, `is_active`, `prompts_json`, `prompt_order_json`, `sampling_params_json`, `regex_scripts_json`, `formatting_json`, `version`, `created_at`, `updated_at` |
| `llm_providers` | 上游 LLM 渠道表（`MultiFernet` 密文凭据与健康探活状态） | `id`, `name`, `provider_type`, `base_url`, `encrypted_api_key`, `api_key_masked`, `custom_headers_json`, `timeout_seconds`, `allow_local_ollama`, `is_active`, `priority`, `last_health_status`, `last_health_checked_at`, `created_at`, `updated_at` |
| `llm_models` | 规范化 LLM 模型目录、双币单价与能力元数据表 | `id`, `provider_id`, `model_key`, `display_name`, `tier`, `currency`, `cost_per_turn`, `input_price_per_1k`, `output_price_per_1k`, `context_window`, `max_output_tokens`, `supports_reasoning`, `supports_embedding`, `is_enabled`, `is_public`, `default_preset_id`, `sort_order`, `created_at`, `updated_at` |

### 4. 对话会话、DAG 剧情树与叙事状态机域（迁移 `0002`）

| 表名 | 用途 | 核心字段与索引约束 |
| :--- | :--- | :--- |
| `chat_sessions` | 用户与角色卡对话会话主表 | `id`, `user_id`, `character_id`, `title`, `active_branch_id`, `model_id`, `preset_id`, `mounted_worldbook_ids`, `message_count`, `is_pinned`, `is_archived`, `last_message_at`, `created_at`, `updated_at` |
| `story_branches` | DAG 剧情分支表（分叉起点与当前叶节点指针） | `id`, `session_id`, `name`, `parent_branch_id`, `fork_message_id`, `head_message_id`, `is_default`, `status`, `created_at`, `updated_at` |
| `chat_messages` | 对话 DAG 消息节点表（父指针、思考链、Token 与计费追踪） | `id`, `session_id`, `branch_id`, `parent_message_id`, `role`, `content`, `thinking_content`, `status`, `finish_reason`, `model_key`, `input_tokens`, `output_tokens`, `charged_currency`, `charged_amount`, `run_id`, `context_trace_json`, `is_deleted`, `created_at`, `updated_at` |
| `chat_control_panels` | 会话级 38 变量主控台、玩家人设与长期记忆块表 | `session_id`, `user_name`, `user_persona`, `custom_prompt`, `variables_json`, `memory_blocks_json`, `text_replacements_json`, `bgm_enabled`, `tts_voice`, `version`, `created_at`, `updated_at` |
| `chat_narrative_states` | 会话级 6-Tab 纯语义结构化叙事状态机表 | `session_id`, `branch_id`, `turn_count`, `time_location_json`, `protagonist_json`, `relationships_json`, `inventory_json`, `quests_json`, `events_json`, `version`, `created_at`, `updated_at` |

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
    users ||--o{ characters : "1:N 创作角色"
    characters ||--|| character_metrics : "1:1 热度指标"
    characters ||--o{ character_interactions : "1:N 点赞收藏评分"
    characters ||--o{ character_comments : "1:N 评论回复"
    users ||--o{ world_books : "1:N 单轨世界书"
    world_books ||--o{ world_book_entries : "1:N HNSW 向量词条"
    users ||--o{ mod_items : "1:N 创作 Mod"
    users ||--o{ user_mod_purchases : "1:N 购买凭证"
    users ||--o{ user_active_mods : "1:N 激活优先级"
    llm_providers ||--o{ llm_models : "1:N 规范化模型"
    tavern_presets ||--o{ llm_models : "默认预设"
    users ||--o{ chat_sessions : "1:N 会话"
    chat_sessions ||--o{ story_branches : "1:N DAG 分支"
    story_branches ||--o{ chat_messages : "1:N 树节点消息"
    chat_sessions ||--|| chat_control_panels : "1:1 38 变量主控"
    chat_sessions ||--|| chat_narrative_states : "1:1 6-Tab 状态机"
    admin_departments ||--o{ admin_users : "1:N 隶属"
    admin_users }o--o{ admin_roles : "admin_user_roles"
    admin_roles }o--o{ admin_permissions : "admin_role_permissions"
```

---

## 四、 强制数据库治理约束

1. **主键与时间规范**：核心实体统一使用 `UUID` 主键与 UTC `TIMESTAMP WITH TIME ZONE`（`DateTime(timezone=True)`）；所有外键配备前导索引。
2. **CSO 资金安全不变量**：余额字段统一使用 `BIGINT` + `CHECK (... >= 0)`；跨账户转账/打赏/付费 Mod 分成强制按 `user_id` 升序加 `SELECT ... FOR UPDATE` 行锁；所有写账接口强制校验 `Idempotency-Key` 唯一键。
3. **只追加表引擎级防篡改**：`audit_logs` 与 `wallet_transactions` 仅允许 `POSTGRES_APP_USER` 执行 `SELECT, INSERT`，任何应用层 `UPDATE / DELETE` 均由 PostgreSQL 权限引擎直接阻断。
4. **单轨世界书与 DAG 无环约束**：角色卡内嵌 `character_book` 导入时统一写入 `world_books` / `world_book_entries`；`world_book_entries.embedding` 建立部分 `HNSW (vector_cosine_ops)` 索引；`chat_messages` 通过 `parent_message_id` 支持单次 `WITH RECURSIVE` CTE 祖先回溯，避免循环外键与多轮查询。
