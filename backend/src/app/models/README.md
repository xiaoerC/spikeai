# `backend/src/app/models`

本目录承载 SQLAlchemy 2.0 异步 ORM 数据模型基类与领域实体声明，严禁在此执行运行期建表逻辑。

## 受管模块

- `[base.py:Base]`：全站 ORM 声明基类及 `UUIDPrimaryKeyMixin`、`TimestampMixin` 混入定义。
- `[user.py:User]`：C 端用户主表 `users`、资料表 `user_profiles`、双币钱包 `user_wallets`、不可变流水账本 `wallet_transactions`、每日签到 `daily_checkins` 及双端轮换令牌 `refresh_tokens`。
- `[admin.py:AdminUser]`：后台部门 `admin_departments`、权限 `admin_permissions`、角色 `admin_roles`、管理员 `admin_users`、多对多关联表及不可篡改审计日志 `audit_logs`。
