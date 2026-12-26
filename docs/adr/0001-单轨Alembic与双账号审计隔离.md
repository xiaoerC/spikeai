# ADR-0001：单轨 Alembic 迁移与双账号审计隔离

* **状态**：已采纳并生效
* **决策方**：Platform Architecture & Security
* **关联模块**：`backend/migrations/`、`backend/src/app/models/`、`backend/src/app/core/database.py`、`docker/`

## 背景与动机

在多角色协作、资金账本与内容审核并存的平台中，数据库变更与应用运行时权限若混为一谈，会引发三类高危风险：
1. 应用启动期调用 `Base.metadata.create_all()` 或散落手工 SQL 脚本，导致多副本并发启动竞争、索引漂移以及无法回滚的半成品表结构；
2. 应用连接账号同时拥有表 Owner 权限，一旦后端出现任意 SQL 注入或逻辑缺陷，攻击者即可删除或篡改 `audit_logs` 与资金流水账本抹除作案痕迹；
3. 历史遗留双轨迁移或无序补丁导致开发、测试与生产 Schema 失真。

## 决策

1. **单轨 Alembic 迁移与禁运行期 DDL**：
   * 全部表结构、索引、约束、`pgvector` 扩展初始化及数据库权限回收脚本均唯一纳入 `backend/migrations/versions/` 线性迁移链管理；
   * 严禁在应用代码或 `lifespan` 启动钩子中调用 `Base.metadata.create_all()` 或执行动态 DDL（由 `scripts/gates.py hygiene` 静态拦截）；
   * 当前 Phase 0 保持干净基座（基线 `0000`），自 Phase 1 首版核心表起全部经 `alembic upgrade head` 演进且强制编写可逆 `downgrade()`。
2. **PostgreSQL 双账号物理权限隔离**：
   * **迁移账号 (`POSTGRES_MIGRATION_USER`)**：作为表 Owner，仅在部署/维护窗口运行 `alembic upgrade/downgrade`，不注入运行时业务进程（生产态仅挂 `DATABASE_URL`）；
   * **运行时账号 (`POSTGRES_APP_USER`)**：最小权限原则，常规业务表仅授予 `SELECT, INSERT, UPDATE, DELETE`；对 `audit_logs` 与资金流水账本表在迁移脚本中显式 `REVOKE UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER`，仅保留 `SELECT, INSERT`。
3. **单一 `asyncpg` 异步连接池**：
   * 后端仅维护唯一基于 `sqlalchemy[asyncio]` + `asyncpg` 的异步连接池，禁止混入同步 `psycopg2`/`psycopg` 驱动抢占连接或阻塞事件循环。

## 备选方案与权衡对比

| 备选方案 | 优点 | 淘汰原因 |
| :--- | :--- | :--- |
| **应用启动期 `create_all()` + 手工补丁 SQL** | 开发初期省去写迁移文件 | 无法追踪字段变更、多实例启动竞态、索引与约束无法安全演进，且无法在 CI 检验 Schema 幂等。 |
| **仅依赖应用层代码约定“不删审计日志”** | 单数据库账号配置简单 | 防君子不防漏洞；一旦应用层受损或出现误操作接口，无法从存储引擎层阻断篡改。 |
| **引入独立外部审计数据库实例** | 物理隔离最彻底 | 运维复杂度与跨库事务一致性成本过高，双账号同库权限隔离在单 PG 16 下已具备引擎级不可篡改保证。 |

## 影响、代价与约束

* **正向收益**：任何环境从空库执行 `alembic upgrade head` 即可得到 100% 一致的 Schema 与权限态；数据库引擎层物理阻断 `audit_logs` 与账本记录篡改，可直接纳入真 PG 集成测试验证。
* **代价**：开发者与运维须同时维护 `.env` 中的 `MIGRATION_DATABASE_URL` 与 `DATABASE_URL`，新增表迁移需额外核对对 `POSTGRES_APP_USER` 的授权语句。

## 复审触发条件

* 当审计日志与资金账本单表数据量超过亿级行、需要引入 PostgreSQL 原生时间分区或归档冷存储时，复审迁移脚本的分区管理与只读归档策略。
