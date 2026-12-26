## 变更摘要

<!-- 简述本次 PR 解决的问题、核心设计决策及关联单号 -->

- 变更类型：`[ ] feat` / `[ ] fix` / `[ ] refactor` / `[ ] perf` / `[ ] docs` / `[ ] chore`
- 影响范围：`[ ] backend` / `[ ] frontend` / `[ ] admin` / `[ ] packages/api-types` / `[ ] docker` / `[ ] scripts` / `[ ] docs`

---

## 工程门禁与契约核对（必选）

- [ ] **统一门禁通过**：已运行 `uv run --project backend python scripts/gates.py all`（或受影响范围子集）全部通过。
- [ ] **OpenAPI 零漂移**：若变更后端路由或 Pydantic Schema，已执行 `pnpm run gen:api-types` 并通过 `pnpm run check:api-types`。
- [ ] **目录契约 README 同步**：新增/删除/重命名受管代码文件时，已同步更新同级 `README.md`。
- [ ] **数据库单轨迁移**：若修改 ORM 模型，已生成 Alembic 迁移、验证 `upgrade` / `downgrade` 且未在运行期代码引入 `create_all`，并同步更新 `docs/architecture/data-dictionary.md`。
- [ ] **安全不变量复核**：
  - [ ] C 端与管理端 JWT 密钥严格隔离（`JWT_CLIENT_SECRET` vs `JWT_ADMIN_SECRET`）
  - [ ] 渠道密钥经 `MultiFernet` 加密落库，无明文密钥入库或写入日志
  - [ ] 资金与积分变动均在事务行锁 (`FOR UPDATE`) 与幂等账本下完成
  - [ ] MinIO / PostgreSQL / Redis 仅绑定内网或 `127.0.0.1`，不向公网直接暴露

---

## 验证记录

- 自动化测试：
- 手工 / 联调验证：
- 回滚方案（如涉及迁移或生产配置变更）：
