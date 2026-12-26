# `app.services.worldbook` 单轨世界书与混合召回服务包

承载世界书 Aho-Corasick 版本化关键词扫描、pgvector HNSW 语义增强平滑降级召回、
权限防越权隔离以及世界书与词条的 CRUD 与 SillyTavern JSON 双向导入导出能力。

## 同级源码文件

- `[scanner.py:scan_worldbook_entries]`：基于 `pyahocorasick.Automaton` 的版本化 LRU 自动机缓存、大小写不敏感主关键词触发、`selective` 四类次级逻辑与深度上限受控的防环递归扫描，另提供 `[scanner.py:compute_content_digest]` 与 `[scanner.py:estimate_token_count]`。
- `[retriever.py:recall_worldbooks]`：世界书四步混合召回引擎，实施所有权与角色作用域防越权过滤、常驻/关键词/pgvector 语义融合、异常平滑降级与按 Token 预算贪心截断，导出 `[retriever.py:WorldBookHit]` 与 `[retriever.py:WorldBookRecallResult]`。
- `[worldbook_service.py:WorldBookService]`：世界书与词条全量 CRUD（含正文摘要重算、待重算向量清空与版本号递增缓存失效）、SillyTavern 字典/数组 JSON 导入导出与单书召回调试入口。
