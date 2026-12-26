# `app.services` 领域业务服务层

承载无 HTTP 传输细节耦合的领域业务逻辑、短事务编排与安全策略落地。

## 同级源码文件

- `[auth_service.py:AuthService]`：C 端注册（含邀请奖励原子发放）、登录、Refresh Token 轮换重放吊销、登出与改密。
- `[user_service.py:UserService]`：C 端用户资料查询、编辑与邀请汇总。
- `[wallet_service.py:WalletService]`：CSO 双币悲观行锁账本、升序防死锁打赏、每日签到与聊天三段短事务预冻结原语。
- `[admin_auth_service.py:login_admin]`：管理后台独立登录、令牌轮换、动态菜单树裁剪与自主改密。
- `[admin_rbac_service.py:list_department_tree]`：组织部门、权限树、角色与管理员动态 RBAC 及绝对防提权防线。
- `[admin_finance_service.py:adjust_user_wallet]`：后台财务流水查询、强幂等人工调账与单次防重放反向冲正。
- `[admin_audit_service.py:list_audit_logs]`：不可篡改审计日志多维只读分页查询。
