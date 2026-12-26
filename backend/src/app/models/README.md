# `backend/src/app/models`

本目录承载 SQLAlchemy 2.0 异步 ORM 数据模型基类与领域实体声明，严禁在此执行运行期建表逻辑。

## 受管模块

- `[base.py:Base]`：全站 ORM 声明基类及 `UUIDPrimaryKeyMixin`、`TimestampMixin` 混入定义。
- `[user.py:User]`：C 端用户主表 `users`、资料表 `user_profiles`、双币钱包 `user_wallets`、不可变流水账本 `wallet_transactions`、每日签到 `daily_checkins` 及双端轮换令牌 `refresh_tokens`。
- `[admin.py:AdminUser]`：后台部门 `admin_departments`、权限 `admin_permissions`、角色 `admin_roles`、管理员 `admin_users`、多对多关联表及不可篡改审计日志 `audit_logs`。
- `[character.py:Character]`：角色卡主表 `characters`、统计热度表 `character_metrics`、用户互动 `character_interactions`、评论 `character_comments` 与创作者关注 `character_follows`。
- `[world_book.py:WorldBook]`：单轨世界书主表 `world_books` 与含 `pgvector` 向量列的词条表 `world_book_entries`。
- `[mod.py:ModItem]`：Mod 模组表 `mod_items`、付费购买凭证 `user_mod_purchases` 与用户激活优先级矩阵 `user_active_mods`。
- `[tavern.py:TavernPreset]`：酒馆模块化提示词、采样参数与安全正则预设持久化表 `tavern_presets`。
- `[llm.py:LLMProvider]`：多协议加密上游渠道表 `llm_providers` 与规范化模型目录表 `llm_models`。
- `[chat.py:ChatSession]`：对话会话 `chat_sessions`、DAG 分支 `story_branches`、消息树节点 `chat_messages`、38 变量主控台 `chat_control_panels` 与 6-Tab 叙事状态机 `chat_narrative_states`。
