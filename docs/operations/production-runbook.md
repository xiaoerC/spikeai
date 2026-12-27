# SpikeAI v2 部署与安全运维手册 (Production Runbook)

> **Owner**: Platform SRE & Architecture · **Status**: Active · **安全模型**: [SECURITY.md](../../SECURITY.md) · **相关决策**: [ADR-0001](../adr/0001-单轨Alembic与双账号审计隔离.md) · [ADR-0003](../adr/0003-三段短事务SSE与CSO资金行锁账本.md)

本手册覆盖 **SpikeAI (叙梦 Naro) v2** 本机 Docker 基础设施运维、生产容器拓扑部署、双账号单轨 Alembic 迁移与回滚、`MultiFernet` 渠道密钥零停机轮换以及备份灾备与高频排错 SOP。

---

## 一、 服务拓扑与端口规划

| 服务组件 | 本机开发端口 | 生产网络暴露原则 | 核心职责 |
| :--- | :--- | :--- | :--- |
| `frontend` (Nginx / Vite) | `5173` | 对外（经 TLS 反向代理） | C 端 React 19 静态资源 + 反代 `/api/v1/*`（SSE 路径独立关闭缓冲 `proxy_buffering off`） |
| `admin` (Nginx / Vite) | `3000` | 建议仅内网 / VPN / IP 白名单暴露 | 运营管理后台 React 19 + AntD 5 静态资源 + 反代 `/api/v1/admin/*` |
| `backend` (FastAPI) | `8080` | 仅内网（禁止直接暴露公网） | 业务 API、多协议 LLM 网关、三段短事务 SSE 与对象流式代理 |
| `postgres` (`pgvector:pg16`) | `5432` | 仅本机 `127.0.0.1` / 隔离内网 | 业务元数据、资金账本、不可篡改审计与 `pgvector` HNSW 向量索引 |
| `redis` (`redis:7-alpine`) | `6379` | 仅本机 `127.0.0.1` / 隔离内网 | 令牌黑名单、`token_version` 缓存、分级限流、幂等锁与 SSE Abort 总线 |
| `minio` | `9000` / `9001` | 仅本机 `127.0.0.1` / 隔离内网 | 角色卡 PNG、头像与音频资产存储（**严禁浏览器直连**） |

---

## 二、 本机 Docker 启动与验证 SOP

```bash
# 1. 从模板初始化 .env（务必替换全部 change_me 占位口令）
cp .env.example .env

# 2. 启动本机 PostgreSQL 16 (pgvector) / Redis 7 / MinIO
docker compose --env-file .env -f docker/docker-compose.yml up -d

# 3. 检查容器健康状态
docker compose --env-file .env -f docker/docker-compose.yml ps
```

* 核验要点：PostgreSQL 启用 `vector` 扩展，且已分别创建迁移账号 `POSTGRES_MIGRATION_USER`（表 Owner）与运行时最小权限账号 `POSTGRES_APP_USER`。

---

## 三、 生产容器部署与双账号迁移回滚 SOP

### 1. 部署前安全密钥自检
生产环境部署前必须确认以下配置项已替换为独立高熵随机值（详见 [.env.example](../../.env.example)）：
* `JWT_CLIENT_SECRET` 与 `JWT_ADMIN_SECRET`：互不相同，长度均 `>= 32` 字符；
* `SPIKEAI_FERNET_KEYS`：由 `cryptography.fernet.Fernet.generate_key()` 生成；
* `POSTGRES_MIGRATION_PASSWORD` 与 `POSTGRES_APP_PASSWORD`：独立强口令，且**生产运行时业务容器仅注入 `DATABASE_URL`（应用账号），不注入 `MIGRATION_DATABASE_URL`**；
* `CORS_ORIGINS`：精确锁定实际前端与后台域名，严禁配置 `*`。

### 2. 单轨 Alembic 迁移升级与幂等种子初始化
```bash
# 1. 升级前强制执行逻辑快照备份
docker exec spikeai-postgres pg_dump -U "$POSTGRES_MIGRATION_USER" -Fc "$POSTGRES_DB" \
  > "runtime/backups/pg_${POSTGRES_DB}_$(date +%Y%m%d_%H%M%S).dump"

# 2. 仅在临时一次性任务容器中使用迁移账号执行单轨迁移（0001–0002，严禁应用运行期 DDL）
uv run --directory backend alembic upgrade head
uv run --directory backend alembic current

# 3. 首次上线幂等初始化内置 RBAC 权限树与超级管理员（生产环境必须配置 SEED_SUPERADMIN_PASSWORD）
uv run --project backend python backend/scripts/seed_init.py
```

### 3. 核验双账号审计与账本不可篡改防线
迁移完成后，使用运行时账号 `POSTGRES_APP_USER` 连接数据库验证以下操作必须被引擎拒绝（`permission denied`）：
```sql
DELETE FROM audit_logs WHERE 1 = 0;
UPDATE audit_logs SET action = 'tampered' WHERE 1 = 0;
```
（对应资金流水账本表落盘后执行相同防篡改验证。）

### 4. 迁移失败与版本回滚预案
1. **单次迁移执行报错**：PostgreSQL DDL 具备事务原子性，报错将自动回滚该版本修订，严禁登录生产库手工 `ALTER TABLE` 临时补丁；
2. **上线后需紧急回退一个修订**：先暂停业务写入流量，验证目标迁移具备完整可逆 `downgrade()` 后使用迁移账号执行：
   ```bash
   uv run --project backend alembic downgrade -1
   ```
3. **跨多版本或含不可逆数据变更回退**：停写应用容器，使用升级前 `pg_dump` 备份经 `pg_restore --clean --if-exists --no-owner` 整库恢复，并同步回滚前后台与后端镜像版本。

---

## 四、 `MultiFernet` 模型渠道密钥零停机轮换 SOP

当需要例行轮换或应急更换 `SPIKEAI_FERNET_KEYS`（用于加密 LLM 渠道 API Key）时，**严格按以下 5 步执行，严禁直接覆盖旧密钥导致现有渠道全部解密失败**：

1. **生成新 Fernet 密钥**：
   ```bash
   uv run --project backend python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
2. **配置双密钥（新密钥在前、旧密钥在后）**：
   将部署环境中的 `SPIKEAI_FERNET_KEYS` 更新为 `<NEW_KEY>,<OLD_KEY>`，滚动重启后端服务（此时新写入自动用 `<NEW_KEY>` 加密，旧记录仍可由 `<OLD_KEY>` 无缝解密）。
3. **核验与单事务在线轮换**：
   在管理后台「模型渠道治理」页触发「一键轮换全部密钥」（或调用 `POST /api/v1/admin/llm/providers/rotate-keys`，需 `admin:llm:write` 权限），后端在单个数据库事务内对全部加密渠道调用 `MultiFernet.rotate()` 更新为 `<NEW_KEY>` 密文，任一异常整批回滚且严禁打印明文。
4. **下线旧密钥与只读探活**：
   确认接口返回全量渠道重加密成功后，将 `SPIKEAI_FERNET_KEYS` 收敛为仅保留 `<NEW_KEY>` 并再次滚动重启后端，随后通过管理后台「探活」（`POST /api/v1/admin/llm/providers/{provider_id}/probe`）复验全部启用渠道可用。

---

## 五、 反向代理 SSE 配置要点与高频故障排查

### 1. Nginx SSE 推流必配项
针对流式对话路由（`/api/v1/chat/*/stream` 或 `/api/v1/sessions/*/messages/stream`），反向代理必须单独禁用缓冲与延长读超时，否则客户端将收不到逐字打字机推送：
```nginx
proxy_http_version 1.1;
proxy_set_header Connection "";
proxy_buffering off;
proxy_cache off;
chunked_transfer_encoding on;
proxy_read_timeout 300s;
```

### 2. 高频运维故障排查表

| 现象 | 排查方向 | 应急处置 |
| :--- | :--- | :--- |
| **SSE 对话首字极慢或整段一次性弹出** | 反代未关闭 `proxy_buffering` 或未透传 `X-Accel-Buffering: no` | 核对 Nginx 对应 location 配置并重载 Nginx |
| **高并发下 PostgreSQL 连接池耗尽** | 排查是否出现违反三段短事务红线的流式持锁代码，或检查 `DB_POOL_SIZE` 配置 | 查询 `pg_stat_activity` 定位 `idle in transaction` 会话并立即按 ADR-0003 修复 |
| **后台添加模型渠道报 `SSRF_BLOCKED`** | 渠道 `base_url` 解析指向私网/回环/云元数据段 | 属 `network_guard` 安全红线阻断；如确需接入本机可控 Ollama，通过显式受控白名单环境变量配置 |
| **钱包存在长期未解冻的预冻结余额** | 后端实例在 Stage 2 推流中途被 OOM 或 `SIGKILL` 强杀导致未进入 Stage 3 | 检查后端异常日志并触发超时预冻结对账补偿任务安全解冻，核对审计日志 |
| **C 端或 Admin 端报大量 `401 UNAUTHORIZED`** | 核查 `JWT_CLIENT_SECRET` / `JWT_ADMIN_SECRET` 是否错配或跨端混用，以及 Redis 令牌版本缓存状态 | 核对两端环境变量与系统时钟（NTP），确认未混淆双端密钥 |
