# SpikeAI v2 安全架构、威胁模型与合规说明 (SECURITY)

> **Owner**: Platform Security & Architecture · **Status**: Active · **相关决策**: [ADR-0001](docs/adr/0001-单轨Alembic与双账号审计隔离.md) · [ADR-0003](docs/adr/0003-三段短事务SSE与CSO资金行锁账本.md) · [ADR-0004](docs/adr/0004-可插拔叙事管线与多协议LLM网关.md) · [ADR-0005](docs/adr/0005-单轨世界书pgvector与CSP安全沙箱.md)

本文档定义 **SpikeAI (叙梦 Naro) v2** 的纵深防御边界、STRIDE 威胁模型、密钥与凭证治理以及应急响应规范。

---

## 一、 不可违反的核心安全红线

1. **双端独立 JWT 密钥与 `aud` 强隔离**：
   * C 端用户令牌仅由 `JWT_CLIENT_SECRET` 签发，声明 `aud = "spikeai:client"`；
   * 运营后台管理员令牌仅由 `JWT_ADMIN_SECRET` 签发，声明 `aud = "spikeai:admin"`；
   * 后端 C 端依赖与 Admin 端依赖各自硬绑定对应密钥与受众（`audience`），任一端令牌跨端调用立即返回 `401 UNAUTHORIZED`；统一使用 `PyJWT` 显式锁定算法白名单（禁止 `alg=none` 及密钥混淆），并结合 `token_version` 与 Redis 黑名单支持秒级吊销。
2. **CSO 资金安全：悲观行锁、有序防死锁与强幂等**：
   * 星元（付费币）与月华（活动币）扣费、预冻结、退差、充值回调及后台调账一律通过 `SELECT ... FOR UPDATE` 悲观行锁串行化；
   * 涉及多账户资金划转（如创作者分成或转账）时，**强制按 `user_id` 升序锁定钱包行**，从根源消除 AB-BA 死锁；
   * 所有外部资金写请求与对话扣费流强制校验 `Idempotency-Key` 并在事务内写只追加流水账本，数据库加 `CHECK (balance >= 0)` 兜底防负余额。
3. **SSRF 集中式防护 (`network_guard`)**：
   * 管理后台录入 LLM 渠道 `base_url`、Webhook 或探活测试接口，以及任何服务端发起的 HTTP 外呼，必须经过 `network_guard` 校验；
   * 解析目标主机全部 DNS A/AAAA 记录，默认拦截 `127.0.0.0/8`、`10.0.0.0/8`、`172.16.0.0/12`、`192.168.0.0/16`、`169.254.0.0/16`（含云元数据 `169.254.169.254`）、`::1`、`fc00::/7` 与 `fe80::/10`；仅对显式配置的受控本地 Ollama 白名单放行，同时禁用不可信自动 30x 跳转（或逐跳复检）防止重定向与 DNS Rebinding 绕过。
4. **`MultiFernet` 模型渠道密钥加密与零停机轮换**：
   * 所有外部 LLM 渠道 API Key 均经 `SPIKEAI_FERNET_KEYS`（`cryptography.fernet.MultiFernet`）加密存储，数据库严禁出现明文密钥；
   * 接口响应仅返回脱敏掩码（如 `sk-****abcd`），结构化日志中间件对 `Authorization`、`api_key`、`password`、`token` 字段实行强制正则脱敏；轮换 SOP 见 [production-runbook.md](docs/operations/production-runbook.md)。
5. **DOMPurify + CSP Iframe HTML 安全沙箱**：
   * 角色卡内含的用户投稿 Markdown/富文本严禁直接传入 `dangerouslySetInnerHTML`，轻量 HTML 片段必须经严格标签/属性白名单 `DOMPurify.sanitize()` 净化；
   * 角色卡自定义状态面板（MVU / 富 HTML 卡片）一律隔离渲染在独立 `<iframe sandbox>` 中，**严禁同时配置 `allow-scripts` 与 `allow-same-origin`**，并下发严格 CSP（`default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'` 按需最小化，严禁 `connect-src` 外联与 `form-action`），父子通信仅通过校验 `event.source` 与消息 Schema 的 `postMessage` 桥接。
6. **不可篡改双账号审计日志与对象存储流式代理**：
   * 数据库分离迁移账号 `POSTGRES_MIGRATION_USER` 与运行时最小权限账号 `POSTGRES_APP_USER`；迁移脚本在建表后物理回收 `POSTGRES_APP_USER` 对 `audit_logs` 及资金流水账本的 `UPDATE / DELETE / TRUNCATE / REFERENCES / TRIGGER` 权限，仅保留 `SELECT / INSERT`。
   * MinIO 仅绑定 `127.0.0.1` 或隔离内网，严禁浏览器直连；PNG 角色卡解析强制限制文件尺寸（`MAX_UPLOAD_SIZE_MB`）、图像像素上限（防 Decompression Bomb）与 `tEXt`/`iTXt` 块解压大小上限。

---

## 二、 威胁模型与缓解矩阵 (STRIDE)

| 威胁类别 | 典型攻击路径 | SpikeAI v2 防护机制 | 自动化校验手段 |
| :--- | :--- | :--- | :--- |
| **身份仿冒 (Spoofing)** | C 端令牌重放调用 `/api/v1/admin/*`、暴力破解口令、已登出令牌复用 | 双端独立 JWT 密钥与 `aud` 强校验；Argon2id/scrypt/bcrypt 高成本哈希 + Redis 登录分级限流；`token_version` 与 Redis 黑名单秒级吊销 | 后端双端隔离认证单测 + `security_scan` |
| **数据篡改 (Tampering)** | 并发双击导致超扣/双倍到账、应用层攻破后抹除审计/资金流水、篡改 PNG 角色卡注入恶意载荷 | `FOR UPDATE` 行锁 + 按 `user_id` 升序锁 + `Idempotency-Key` + `CHECK (>= 0)`；双账号数据库权限物理锁定 `audit_logs` 与账本表；Pillow 严格块白名单与大小上限 | CSO 并发资金单测、真 PG 双账号防篡改集成测试、角色卡编解码单测 |
| **信息泄露 (Information Disclosure)** | SSRF 探测云元数据/内网 Redis、日志或管理接口泄露 LLM API Key、通过 MinIO 猜测他人私有角色卡 | `network_guard` 阻断私网与元数据地址；`MultiFernet` 密文落库 + 日志/响应全局脱敏；对象存储全经后端鉴权流式代理 | `network_guard` 单元测试、`security_scan`、`hygiene` 密钥扫描 |
| **权限提升 (Elevation of Privilege)** | 普通运营越权执行资金调账或修改超级管理员角色、被停用管理员继续操作 | 后台动态 RBAC 权限码声明式守卫（fail-closed）+ 敏感操作强制写不可篡改 `audit_logs` + `token_version` 即时吊销 | Admin RBAC 权限矩阵测试 |
| **拒绝服务 (Denial of Service)** | 恶意并发开启大量长耗时 SSE 耗尽 PG 连接池、上传超大 PNG 触发内存爆炸、恶意 Regex 触发 ReDoS | 三段短事务 SSE（流式期间 0 DB 连接）+ Redis 并发流配额 + `AbortController`/Redis 中断总线；PNG 尺寸/像素双限流；正则引擎超时保护 | SSE 并发与连接池回归测试、角色卡畸形包模糊测试 |
| **前端注入与供应链 (XSS / Supply Chain)** | 恶意角色卡在状态面板植入窃取 JWT 的脚本、第三方依赖高危 CVE | DOMPurify 净化 + 无 `allow-same-origin` 的 `<iframe sandbox>` + 严格 CSP；前端 `lint:ui` 禁裸 `dangerouslySetInnerHTML`；供应链漏洞审计配合 [security/audit-allowlist.json](security/audit-allowlist.json) 时效豁免门禁 | `lint:ui`、CSP 沙箱单测、供应链审计门禁 |

---

## 三、 密钥与敏感凭证治理

配置项模板详见 [.env.example](.env.example)，生产环境启动时由后端 `lifespan` 强制校验密钥非占位符且长度达标：

| 凭证项 | 存储与强度要求 | 轮换与应急策略 |
| :--- | :--- | :--- |
| `JWT_CLIENT_SECRET` / `JWT_ADMIN_SECRET` | 必须互不相同，生产环境强制 `>= 32` 字符高熵随机串 | 按端独立滚动轮换，仅影响对应端重新登录 |
| `SPIKEAI_FERNET_KEYS` | 标准 Fernet Base64 密钥（多密钥逗号分隔，新键在前） | 通过 5 步 `MultiFernet` 零停机在线轮换 SOP 完成重加密（见 [production-runbook.md](docs/operations/production-runbook.md)） |
| `POSTGRES_MIGRATION_PASSWORD` / `POSTGRES_APP_PASSWORD` | 双账号独立强口令，生产运行时容器仅注入 `DATABASE_URL`（应用账号），不注入迁移账号密码 | 独立变更数据库角色口令并滚动更新部署密钥 |
| `REDIS_PASSWORD` / `MINIO_SECRET_KEY` | 强随机口令，基础设施仅监听本机回环或私网段 | 维护窗口同步滚动更新 `.env` / 密钥管理服务 |

* `.env`、真实密钥、数据库备份与 `runtime/` 目录严禁提交至 Git（由 `.gitignore` 与 `pre-commit` 双重拦截）。

---

## 四、 漏洞上报与应急处置

* 发现任意安全隐患（鉴权绕过、资金并发缺陷、SSRF、沙箱逃逸或密钥泄露），请直接私密联系项目安全负责人并附复现步骤与脱敏后的 `X-Request-ID`，**严禁**在公开 Issue 或普通群聊粘贴生产密钥、真实用户令牌或完整复现载荷。
* **止血优先级**：高危漏洞（资金异常/双端越权/沙箱逃逸/密钥泄露）优先执行账号 `token_version` 秒级吊销、受影响渠道停用与 `MultiFernet` 密钥轮换，再推进热修复与回归单测入库。
