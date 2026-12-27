# SpikeAI v2 工程门禁与治理脚本 (`scripts/`)

本目录承载 SpikeAI v2 全仓统一质量门禁、OpenAPI 契约导出、静态安全扫描、供应链豁免校验、目录契约同步、文档防漂移、注释现态守卫与 L2 复核工具。

## 模块与配置清单

| 路径 / 锚点 | 职责 |
|---|---|
| `[gates.py:main]` | 统一质量门禁执行器（`fast` / `static` / `test` / `build` / `hygiene` / `all`，支持 `--only backend\|frontend\|admin\|scripts`、`--serial`、`--agent`） |
| `[env_profiles.py:switch_profile]` | 双环境配置档案管理器（`.env.local` 本机 Docker ⇄ `.env.remote` 公网服务器原子切换与脱敏摘要） |
| `[export_openapi.py:extract_openapi_spec]` | 离线导出 FastAPI OpenAPI 3.1 Schema，调用 `openapi-typescript` 生成与校验 `packages/api-types/src/openapi.d.ts` 及弱响应棘轮 |
| `[security_scan.py:collect_findings]` | 零依赖确定性静态安全扫描器（`SEC001`–`SEC005`）与棘轮门禁（`--strict`） |
| `[security_baseline.json]` | 静态安全扫描存量基线（只减不增） |
| `[readme_sync_check.py:check_readme_sync]` | 目录级契约 `README.md` 同步与防漂移校验器（R1–R6） |
| `[comment_hygiene_check.py:check_comment_hygiene]` | 业务源码注释与 Docstring 现态卫生守卫 |
| `[doc_governance_check.py:check_doc_governance]` | 文档真相源防漂移与死链治理校验器（D1 / D4 / D5 / D6） |
| `[hygiene_check.py:main]` | 全仓卫生汇总门禁（孤儿文件、文档续命警告、根目录白名单、运行期 DDL 禁令、显式 `any` 棘轮、文件规模、README 同步、文档治理、注释现态） |
| `[arch_ratchet_baseline.json]` | `inline_styles`、`explicit_any`、`openapi_weak_responses` 与 `openapi_exempt_ops` 棘轮基线 |
| `[supply_chain_audit.py:load_and_validate_allowlist]` | 供应链时效豁免清单校验与 `pnpm audit` / `pip-audit` 依赖 CVE 审计封装 |
| `[review_diff.py:build_review_report]` | 风险分层 Diff 摘要（Tier 1 / 2 / 3）与测试断言防弱化扫描器 |
| `ocr-review.ps1` | L2 独立语义复核与 OpenCodeReview 本地控制台脚本 |
| `tests/` | 门禁与治理脚本集群的 pytest 回归单元测试套件 |
