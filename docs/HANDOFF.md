# 研发与 Agent 快速接手指南 (HANDOFF)

> 本指南面向新接手的研发工程师与 AI Agent，涵盖本机环境启动、端口锁定、OpenAPI 契约同步、权威门禁命令与高频故障排查。
> 核心规范见 [AGENTS.md](../AGENTS.md)，现状进度见 [STATUS.md](STATUS.md)，生产部署见 [production-runbook.md](operations/production-runbook.md)。

---

## 1. 仓库入口与端口锁定

| 目录 / 包 | 角色与端口 | 技术栈与包管理 | 关键关注路径 |
| :--- | :--- | :--- | :--- |
| `backend/` | 主控与叙事后端 **`:8080`** | Python `>= 3.12` (`uv`) + FastAPI + SQLAlchemy 2.0 Async | `backend/src/app/main.py`、`backend/src/app/core/`、`backend/migrations/` |
| `frontend/` | C 端应用 **`:5173`** | React 19 + TS + Vite 6 + Tailwind CSS v4 (`pnpm`) | `frontend/src/`、`frontend/.agents/skills/` |
| `admin/` | 运营管理后台 **`:3000`** | React 19 + TS + Vite 6 + Ant Design 5 + Tailwind v4 (`pnpm`) | `admin/src/`、`admin/.agents/skills/` |
| `packages/api-types/` | 前后台共享 OpenAPI 类型真源 | `openapi-typescript` (`pnpm`) | `packages/api-types/src/openapi.d.ts` |
| `docker/` | 本机基础设施编排 | Docker Compose（绑定 `127.0.0.1`） | PostgreSQL 16 (`:5432`) / Redis 7 (`:6379`) / MinIO (`:9000`, `:9001`) |
| `scripts/` | 质量门禁、OpenAPI 与文档防漂移 | Python 3.12 (`uv run --project backend`) | `scripts/gates.py`、`scripts/ocr-review.ps1` |

---

## 2. 本机一键启动流程

### 步骤 1：初始化双套环境并启动本机基础设施（支持 `local` ⇄ `remote` 一键切换）
```bash
# 1. 一键生成两套独立配置档案：.env.local（本机 Docker 强随机密钥）与 .env.remote（公网服务器模板）
uv run --project backend python dev.py env init

# 2. 查看当前激活环境与两套档案脱敏连接摘要
uv run --project backend python dev.py env

# 3. 随时切换环境（原子同步至生效 .env，不覆盖原始档案）
uv run --project backend python dev.py env use local   # 本机 Docker (PG16/Redis7/MinIO)
uv run --project backend python dev.py env use remote  # 公网服务器环境

# 4. 启动 / 停止本机 Docker PostgreSQL 16 (pgvector) + Redis 7 + MinIO
uv run --project backend python dev.py infra-up
docker compose --env-file .env.local -f docker/docker-compose.yml ps
# 切到 remote 时可按需释放本机容器内存（保留数据卷）：
uv run --project backend python dev.py infra-down
```

### 步骤 2：安装并同步前后端依赖
```bash
uv sync --project backend
pnpm install
```

### 步骤 3：数据库迁移与幂等种子初始化
```bash
# 1. 使用 MIGRATION_DATABASE_URL (POSTGRES_MIGRATION_USER) 执行单轨迁移 (0001–0002，共 29 张核心表)
uv run --directory backend alembic upgrade head
uv run --directory backend alembic current

# 2. 幂等初始化总控中心根部门、权限树、内置角色与 superadmin 超级管理员
uv run --project backend python backend/scripts/seed_init.py
```
严禁在业务代码内执行 `Base.metadata.create_all()` 或手工修改生产库表结构。开发环境首次运行 `seed_init.py` 且未设置 `SEED_SUPERADMIN_PASSWORD` 时，会在标准错误流打印一次随机强初始密码，请登录后立即修改。

### 步骤 4：启动三端服务并验证健康探针
```bash
# 后端 (:8080)
uv run --project backend uvicorn app.main:app --reload --host 127.0.0.1 --port 8080

# C 端前端 (:5173)
pnpm dev:frontend

# 运营管理后台 (:3000)
pnpm dev:admin
```
启动后访问 `http://127.0.0.1:8080/health`、`http://127.0.0.1:5173` 与 `http://127.0.0.1:3000` 确认三端底座均响应正常。

---

## 3. OpenAPI 单真源同步工作流

只要修改了 `backend/src/app/schemas/` 或 `backend/src/app/api/v1/` 的任何出入参字段或路由签名，**必须立即执行**：

```bash
pnpm run gen:api-types      # 导出后端 OpenAPI 并生成 packages/api-types/src/openapi.d.ts
pnpm run check:api-types    # 校验当前代码与已生成类型文件零漂移
pnpm -r typecheck           # 验证 frontend 与 admin 全量通过 TypeScript 类型检查
```

* 前后台禁止手写与后端接口平行的 DTO 类型；所有请求/响应类型均直接从 `@spikeai/api-types` 派生。

---

## 4. 权威门禁命令 (`scripts/gates.py`)

```bash
# 1. 开发期秒级快检（按 git 变更智能路由 + 输出关联文档同步提醒）
uv run --project backend python scripts/gates.py fast --agent

# 2. 静态质量与安全检查（ruff + mypy + tsc + biome + lint:ui + openapi + security）
uv run --project backend python scripts/gates.py static

# 3. 单元测试（backend pytest + frontend/admin vitest）
uv run --project backend python scripts/gates.py test

# 4. 生产构建（@spikeai/api-types + frontend + admin）
uv run --project backend python scripts/gates.py build

# 5. 全仓卫生与文档真相源防漂移校验（注释现态、any 棘轮、孤儿文件、D1–D5）
uv run --project backend python scripts/gates.py hygiene

# 6. 合入前全量卡点（与 CI 完全一致）
uv run --project backend python scripts/gates.py all --agent

# 7. 运行真 PostgreSQL 16 集成测试（需本机 PG 16 + pgvector 容器已就绪）
SPIKEAI_RUN_PG_INTEGRATION=1 uv run --directory backend pytest tests/integration/test_pg_phase1.py tests/integration/test_pg_phase2.py -v

# 8. 运行 C 端 Playwright 真实浏览器回归测试（需先构建 frontend 并启动 preview）
pnpm --dir frontend exec playwright test
```

排查单一端时附加 `--only backend`、`--only frontend`、`--only admin` 或 `--only packages`。

---

## 5. 常见排错手册

| 现象 | 根因定位 | 解决措施 |
| :--- | :--- | :--- |
| **`pnpm run gen:api-types` 报密钥校验失败** | `Settings` 在模块导入期过早执行生产强密钥校验，导致无 `.env` 时无法导出 OpenAPI | 将生产密钥非空/强度校验后置至 FastAPI `lifespan` 启动钩子，导入期保持无副作用 |
| **PostgreSQL 报 `permission denied for table audit_logs`** | 预期安全行为！运行时账号 `POSTGRES_APP_USER` 禁止对 `audit_logs` 与资金账本执行 `UPDATE`/`DELETE` | 仅使用 `INSERT`/`SELECT`；DDL 迁移须显式走 `MIGRATION_DATABASE_URL` |
| **Admin 端 AntD 样式被 Tailwind v4 覆盖或 React 19 报兼容警告** | 缺少 React 19 补丁或 CSS Layer 顺序错乱 | 核查 `admin/src/main.tsx` 首行引入 `@ant-design/v5-patch-for-react-19`，根组件包裹 `<StyleProvider layer>`，且样式首行声明 `@layer theme, base, antd, components, utilities;` |
| **Windows 终端执行 Python 脚本中文乱码或 `Win32Error`** | Windows 控制台默认 GBK 编码或未走 `uv` 虚拟环境 | 统一使用 `uv run --project backend python ...`，并在脚本入口 `reconfigure(encoding="utf-8")` |
| **文档门禁 `doc_governance_check` 报 D4/D5 失败** | Markdown 相对链接指向不存在文件、写了本机绝对路径 URI，或新增文档未在 `docs/README.md` / `docs/adr/README.md` 登记 | 改为仓库真实相对路径并在对应 `README.md` 补全登记 |
| **端口 `:8080` / `:5173` / `:3000` 被占用** | 已有运行中的本机服务实例 | 先检查已有进程是否为当前工作区服务，就绪则直接复用；若为残留僵死进程再由开发者手动清理 |
