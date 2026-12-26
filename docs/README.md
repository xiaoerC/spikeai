# SpikeAI v2 文档中心

本目录归档 **SpikeAI (叙梦 Naro) v2** 的现态工程进度、研发接手指南、架构决策记录（ADR）、技术栈与数据模型现态、统一接口/SSE 契约、部署运维手册、架构减法裁决及 Phase 0–5 总体规划。

全仓协作守则见 [AGENTS.md](../AGENTS.md)，系统拓扑与不变量见 [ARCHITECTURE.md](../ARCHITECTURE.md)，安全威胁模型见 [SECURITY.md](../SECURITY.md)，贡献指南见 [CONTRIBUTING.md](../CONTRIBUTING.md)。

---

## 目录结构

```text
docs/
├── README.md                                  # 本权威索引文档
├── STATUS.md                                  # [现状总览] v2 底座阶段进度、7 大核心闭环排期与零假页面声明
├── HANDOFF.md                                 # [接手指南] 端口锁定、Docker 启动、OpenAPI 同步、gates.py 门禁与排错手册
├── adr/
│   ├── README.md                              # [ADR 索引] ADR-0001..0006 完整决策台账
│   ├── 0001-单轨Alembic与双账号审计隔离.md
│   ├── 0002-C端React19与四断点自适应架构.md
│   ├── 0003-三段短事务SSE与CSO资金行锁账本.md
│   ├── 0004-可插拔叙事管线与多协议LLM网关.md
│   ├── 0005-单轨世界书pgvector与CSP安全沙箱.md
│   └── 0006-前后台React19同构与OpenAPI单真源契约.md
├── architecture/
│   ├── tech-stack.md                          # [权威基线] 三端、@spikeai/api-types 与基础设施技术栈基线
│   └── data-dictionary.md                     # [数据现态] 29 张核心表数据字典 (迁移 0001–0002)、双账号权限规范与 ER 契约
├── api/
│   └── contract-and-sse.md                    # [接口契约] 统一 ApiResponse[T] 信封、标准错误码字典与结构化 SSE 协议
├── operations/
│   └── production-runbook.md                  # [运维手册] 本机 Docker 与生产部署、双账号迁移回滚与 MultiFernet 轮换 SOP
├── reviews/
│   └── architecture-decisions.md              # [裁决记录] v2 架构减法裁决：零包袱、7 大闭环、裁撤假 Mock 与 React 19 同构
└── designs/
    └── v2-master-plan.md                      # [总体规划] SpikeAI v2 总体架构与 Phase 0–5 实施路线图
```

---

## 文档权威性分级

1. **现态基线、契约与安全运维文档（受 `scripts/doc_governance_check.py` 自动化校验）**
   * [STATUS.md](STATUS.md) 与 [HANDOFF.md](HANDOFF.md)：项目诚实现状与研发/Agent 接手入口。
   * [tech-stack.md](architecture/tech-stack.md) 与 [data-dictionary.md](architecture/data-dictionary.md)：三端技术栈基线与数据库迁移现态（29 张核心表，迁移 `0001–0002`）。
   * [contract-and-sse.md](api/contract-and-sse.md) 与 [SECURITY.md](../SECURITY.md)：统一响应信封、错误码字典、结构化 SSE 事件流协议与威胁模型。
   * [production-runbook.md](operations/production-runbook.md)：本机 Docker 启动、容器生产部署、Alembic 双账号迁移回滚与 `MultiFernet` 零停机轮换 SOP。

2. **架构决策记录（不可私自回退的工程硬约束）**
   * [adr/README.md](adr/README.md)：完整登记 ADR-0001 至 ADR-0006。
   * [architecture-decisions.md](reviews/architecture-decisions.md)：v2 重构启动时的架构减法与裁决归档。

3. **总体实施蓝图**
   * [v2-master-plan.md](designs/v2-master-plan.md)：面向 Phase 0–5 的分阶段验收目标、依赖顺序与风险缓解蓝图。
