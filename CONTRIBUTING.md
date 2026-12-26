# 贡献指南 (CONTRIBUTING)

欢迎参与 **SpikeAI (叙梦 Naro) v2** 开发。开始编码前请先阅读 [AGENTS.md](AGENTS.md) 核心守则与 [ARCHITECTURE.md](ARCHITECTURE.md) 模块边界，完整联调与排错指引见 [docs/HANDOFF.md](docs/HANDOFF.md)。

---

## 1. 环境准备与端口基线

| 组件 | 版本要求 | 包管理器 / 工具 | 默认本机端口 |
| :--- | :--- | :--- | :--- |
| Python（`backend/`） | `>= 3.12` | `uv` | `:8080` |
| Node.js（`frontend/`、`admin/`、`packages/`） | `22.x` | `pnpm`（Corepack / `pnpm@11`） | C 端 `:5173` / 后台 `:3000` |
| PostgreSQL 16 (`pgvector`) / Redis 7 / MinIO | 见 `docker/docker-compose.yml` | Docker Compose | PG `:5432` / Redis `:6379` / MinIO `:9000` |

```bash
# 1. 复制环境变量模板并替换占位口令（严禁将 .env 提交入库）
cp .env.example .env

# 2. 启动本机 Docker 基础设施（PostgreSQL 16 + pgvector / Redis 7 / MinIO）
docker compose --env-file .env -f docker/docker-compose.yml up -d

# 3. 同步三端依赖
uv sync --project backend
pnpm install

# 4. 执行单轨 Alembic 迁移（当 Phase 1+ 迁移落盘后）
uv run --project backend alembic upgrade head

# 5. 启动三端开发服务（后端 :8080 / C 端 :5173 / 后台 :3000）
uv run --project backend uvicorn app.main:app --reload --port 8080
pnpm dev:frontend
pnpm dev:admin
```

---

## 2. 分支约定与提交规范

* **分支命名**：
  * 功能开发：`feat/<scope>-<short-topic>`（如 `feat/chat-sse-three-stage`）
  * 缺陷修复：`fix/<scope>-<short-topic>`（如 `fix/wallet-lock-order`）
  * 文档与治理：`docs/<short-topic>` / `chore/<short-topic>`
* **提交信息（Conventional Commits）**：

```text
<type>(<scope>): <简明中文摘要>

feat(wallet): 实现双币钱包按 user_id 升序行锁与幂等账本
fix(sandbox): 阻断角色状态面板 iframe 同时声明 allow-same-origin
docs(adr): 新增前后台 React 19 同构与 OpenAPI 单真源契约决策
```

* 常用 `type`：`feat` / `fix` / `refactor` / `perf` / `test` / `docs` / `chore`。
* 常用 `scope`：`backend` / `frontend` / `admin` / `api-types` / `docker` / `scripts` / `docs` / `ci`。

---

## 3. 本地 Git 钩子 (`pre-commit`)

```bash
uv tool install pre-commit    # 或 pipx install pre-commit
pre-commit install
pre-commit install --hook-type pre-push
pre-commit run --all-files
```

* **`pre-commit`（提交前秒级快检）**：私密密钥检测、后端 `ruff`、前后台 Biome、UI 铁律静态检查与源码卫生扫描。
* **`pre-push`（推送前全量门禁）**：执行 `scripts/gates.py static`、`test` 与 `build`。

---

## 4. 权威门禁命令 (`scripts/gates.py`)

本地、Git 钩子与 CI 统一以 `scripts/gates.py` 为唯一真相入口：

```bash
uv run --project backend python scripts/gates.py fast         # 变更路由秒级快检 + 文档联动提醒
uv run --project backend python scripts/gates.py static       # ruff + mypy + typecheck + biome + lint:ui + openapi + security
uv run --project backend python scripts/gates.py test         # backend pytest + frontend/admin vitest
uv run --project backend python scripts/gates.py build        # api-types + frontend + admin 生产构建
uv run --project backend python scripts/gates.py hygiene      # 现态注释、any 棘轮、孤儿文件与文档防漂移
uv run --project backend python scripts/gates.py all          # 全量门禁（等价于 CI）
```

变更后端 Pydantic Schema 或 FastAPI 路由后，先同步 OpenAPI 类型再跑门禁：

```bash
pnpm run gen:api-types
pnpm run check:api-types
```

---

## 5. Pull Request 检查清单

提交 PR 前请逐项确认：

- [ ] 已运行 `uv run --project backend python scripts/gates.py all` 且全部通过。
- [ ] 修改后端接口或 Schema 后，已同步更新 `packages/api-types/src/openapi.d.ts` 且前后台零手写重复 DTO。
- [ ] 涉及数据库结构变更时仅通过 `backend/migrations/` 单轨 Alembic 迁移，严禁运行期 `create_all()` 或动态 DDL，且已验证 `downgrade()` 可逆。
- [ ] 涉及资金/SSE/认证/SSRF/沙箱的高风险改动已完成 [SECURITY.md](SECURITY.md) 与 [AGENTS.md](AGENTS.md) L1 自审清单检查并补充单元测试。
- [ ] 源码注释与 Docstring 严格遵守**现态铁律**（无日期日记、阶段批号或历史对比），无相对死链与本机绝对路径。
- [ ] 涉及架构、数据模型、错误码或运维策略变更时，已同步更新对应 `docs/` 权威文档。
