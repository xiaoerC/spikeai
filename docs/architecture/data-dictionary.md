# SpikeAI v2 数据库设计与现态数据字典

> **Owner**: Backend & Data Architecture · **Status**: Active · **相关决策**: [ADR-0001](../adr/0001-单轨Alembic与双账号审计隔离.md) · [ADR-0003](../adr/0003-三段短事务SSE与CSO资金行锁账本.md) · [ADR-0005](../adr/0005-单轨世界书pgvector与CSP安全沙箱.md)

---

## 一、 当前数据库现态声明（Phase 0 干净基座）

* **当前 Alembic 迁移基线**：`0000`（**当前已完成工程底座建设，尚未生成首版业务表迁移**）。
* **ORM 模型状态**：`backend/src/app/models/` 尚未落盘业务实体表；所有业务表与双账号权限回收脚本将于 **Phase 1 起通过 `backend/migrations/versions/` 单轨 Alembic 迁移逐阶段正式建表**，并同步在本文件第二节登记精确表名、逐列字段与索引契约。
* **单真源约束**：本文档受 `scripts/doc_governance_check.py`（D1）与 ORM AST 强绑定校验，严禁提前虚报尚不存在的表数量或虚假迁移区间。

---

## 二、 现态已落盘业务表字典

> 当前处于迁移基线 `0000`，尚无已落盘业务表。Phase 1 落盘首版迁移后，本节将按领域补充 Mermaid ER 图及逐表精确列清单（格式：`| 表名 | 用途 | 核心字段与索引约束 |`）。

---

## 三、 强制数据库治理与建模契约（Phase 1–4 实施红线）

在后续各 Phase 编写 SQLAlchemy 2.0 ORM 模型与 Alembic 迁移脚本时，必须严格遵守以下不可违反的契约：

### 1. 主键、时间与类型规范
* **主键策略**：所有核心业务实体统一采用 `UUID` 主键（`uuid4` 或 UUIDv7），对外暴露 ID 严禁使用可预测自增整数暴露业务规模。
* **时间字段**：全部时间列统一使用 `TIMESTAMP WITH TIME ZONE`（`DateTime(timezone=True)`），默认 `server_default=func.now()`，严格存储 UTC 时间。
* **SQLAlchemy 2.0 语法**：全面使用 `Mapped[T]` 与 `mapped_column(...)`，严禁混用 1.x `Column(...)` 旧语法；异步读取关联关系严禁隐式懒加载，统一 `selectinload` / `joinedload`。
* **外键前导索引**：每一条外键列原则上必须配齐对应 B-Tree 索引（或以该外键为前导列的复合索引），防止删除级联与高频关联查询退化为全表扫描。

### 2. 双账号权限隔离与不可篡改表（ADR-0001）
* 迁移全部经 `MIGRATION_DATABASE_URL`（`POSTGRES_MIGRATION_USER`）执行；运行时业务服务仅使用 `DATABASE_URL`（`POSTGRES_APP_USER`）。
* 针对以下两类只追加（Append-Only）核心表，建表迁移必须同步执行引擎级权限回收：
  * **审计日志表（规划名 `audit_logs`）**：对 `POSTGRES_APP_USER` 仅授 `SELECT, INSERT`，显式 `REVOKE UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER`。
  * **资金流水账本表（规划名 `wallet_ledger_entries`）**：同上，确保应用层物理无法篡改或抹除历史资金记录。

### 3. CSO 资金账本与并发锁不变量（ADR-0003）
* 钱包账户余额字段（星元、月华及对应预冻结额度）使用 `BIGINT` 整型最小计量单位存储（严禁使用 `FLOAT`/`DOUBLE` 产生精度漂移），并施加数据库级 `CHECK (... >= 0)` 约束。
* 预冻结记录与充值/调账写操作必须建立 `UNIQUE` 幂等键索引（`(user_id, idempotency_key)` 或全局 `idempotency_key`），并发写必走 `SELECT ... FOR UPDATE` 且多用户按 `user_id` 升序加锁。

### 4. 单轨世界书与 `pgvector` 向量索引规范（ADR-0005）
* 首版启用向量能力前，由 Alembic 迁移执行 `CREATE EXTENSION IF NOT EXISTS vector;`。
* 世界书条目向量列统一建立 `HNSW` 余弦距离索引（`vector_cosine_ops`），并配合归属世界书 ID 与启用状态过滤，确保内嵌世界书与独立世界书严格单轨存储。

### 5. 待落盘领域规划总览（仅作蓝图参考，未建表）

| 规划阶段 | 规划领域 | 核心实体方向（待对应 Phase 迁移正式定型） |
| :--- | :--- | :--- |
| **Phase 1** | 认证、RBAC、审计与角色广场 | C 端用户、Admin 管理员、动态角色权限、不可篡改审计日志、角色卡与 SillyTavern V2/V3 资产索引 |
| **Phase 2** | 对话会话、DAG 剧情树与渠道网关 | 会话表、DAG 消息节点与变体分支表、加密 LLM 渠道与模型配置表 |
| **Phase 3** | 单轨世界书与混合记忆 | 单轨世界书主表、世界书条目与 `pgvector` 向量表、角色/会话挂载关系、叙事正则脚本 |
| **Phase 4** | CSO 双币钱包与计费账本 | 用户双币钱包、预冻结占坑表、只追加资金流水账本、后台调账与充值订单 |
