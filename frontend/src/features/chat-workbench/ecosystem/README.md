# `frontend/src/features/chat-workbench/ecosystem` 目录契约

## 概述

C 端对话工作台右侧 Inspector 的三大叙事生态面板：单轨世界书实时命中与词条维护、Mod 广场付费解锁与激活优先级矩阵、以及持久化酒馆预设与 0.2s 防 ReDoS 安全正则沙箱。

## 接口契约

- `[WorldBookInspectorTab.tsx:WorldBookInspectorTab]`: 单轨世界书检视与管理面板，订阅 `useChatRuntimeStore` 实时高亮本轮命中世界书，提供会话挂载/卸载、新建世界书与详情展开入口。
- `[WorldBookDetailPanel.tsx:WorldBookDetailPanel]`: 世界书展开详情与召回调测子面板，承接词条列表展示、启停切换、经 `ConfirmDialog` 二次确认删除及混合召回调试（含语义降级提示）。
- `[WorldBookEntryForm.tsx:WorldBookEntryForm]`: 单轨世界书词条新增/编辑表单组件，支持主/次关键词、次级过滤逻辑、常驻注入开关、注入锚点位置与正文校验，并导出 `[WorldBookEntryForm.tsx:WORLDBOOK_POSITION_LABELS]` 锚点标签映射。
- `[ModMatrixTab.tsx:ModMatrixTab]`: Mod 生态双视图主面板，承接「已激活矩阵」升序优先级上下移动重排、启停控制与聚合多锚点补丁统计摘要展示。
- `[ModMarketSubView.tsx:ModMarketSubView]`: Mod 广场检索与购买解锁子视图，提供分类筛选、关键词搜索、经 `ConfirmDialog` 二次确认的幂等付费解锁与启停控制，并导出 `[ModMarketSubView.tsx:MOD_CATEGORY_LABELS]` 分类标签映射。
- `[TavernPresetTab.tsx:TavernPresetTab]`: 酒馆预设管理主面板，区分系统只读预设与个人可编辑预设，支持会话绑定切换、采样参数与主提示词槽位维护及二次确认删除。
- `[TavernRegexSandbox.tsx:TavernRegexSandbox]`: 酒馆 0.2s 防 ReDoS 受控安全正则测试折叠卡，实时展示替换结果、命中次数、执行耗时与超时熔断提示。

## 核心不变量

- 全目录严禁出现裸 `<button>`、静态 `style={{`、原生 `alert`/`confirm`/`prompt` 与硬锁窄屏容器，破坏性操作与付费解锁一律经 `ConfirmDialog` 确认。
- 付费 Mod 购买请求强制经 `createIdempotencyKey` 生成幂等键并同步刷新钱包余额与 Mod 列表缓存。
- 所有业务模型严格引用 `@/types/api`（`@spikeai/api-types` 单真源），禁止手写重复接口类型或使用 `any`。
