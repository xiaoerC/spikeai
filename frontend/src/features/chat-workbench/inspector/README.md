# `frontend/src/features/chat-workbench/inspector` 目录契约

## 概述

C 端对话工作台右侧统一 Inspector 面板目录，承接 6-Tab 纯语义 RPG 叙事状态机、38 变量主控台与长期记忆块配置、角色档案快捷检视以及实时透明指标模型选择器。

## 接口契约

- `[NarrativeStatePanel.tsx:NarrativeStatePanel]`: 6-Tab 纯语义叙事状态机主面板，负责回合数展示、时空就地微调保存与分栏路由。
- `[NarrativeStateListTabs.tsx:ProtagonistTabView]`: 叙事状态机子分栏视图集合，导出主角 `[NarrativeStateListTabs.tsx:ProtagonistTabView]`、关系 `[NarrativeStateListTabs.tsx:RelationshipsTabView]`、背包 `[NarrativeStateListTabs.tsx:InventoryTabView]`、任务 `[NarrativeStateListTabs.tsx:QuestsTabView]` 与世界事件 `[NarrativeStateListTabs.tsx:EventsTabView]`。
- `[controlVariablesMeta.ts:CONTROL_VARIABLES_META]`: 与后端 `DEFAULT_CONTROL_VARIABLES` 逐键对齐的 38 项主控变量中文元数据与分组定义，同时导出 `[controlVariablesMeta.ts:CONTROL_VARIABLE_GROUPS]` 与 `[controlVariablesMeta.ts:DEFAULT_CONTROL_VARIABLES_MAP]`。
- `[ControlPanelEditor.tsx:ControlPanelEditor]`: 会话级主控台主编辑器，管理玩家人设与系统提示词、表单校验、保存提交及乐观锁版本冲突刷新恢复。
- `[ControlVariablesSection.tsx:ControlVariablesSection]`: 38 项主控变量分组筛选、关键词搜索与按类型渲染编辑控件子面板。
- `[ControlMemorySection.tsx:ControlMemorySection]`: 主控台长期记忆块与词表替换规则子面板，支持新增、启停、作用范围切换与单项删除。
- `[CharacterInfoTab.tsx:CharacterInfoTab]`: Inspector 角色档案快捷面板，展示 3:4 紧凑封面、标签、人设与场景设定、经 `SafeHtml` 净化的角色序言及完整角色页跳转入口。
- `[ModelSelectorSheet.tsx:ModelSelectorSheet]`: 基于 `AdaptiveSheet` 的实时透明指标模型选择器，按模型档位筛选并展示单轮预冻结费用、上下文窗口、TTFT、成功率、截断率与负载水位。

## 核心不变量

- 6-Tab 叙事状态机坚持纯前端语义渲染，零信任后端 HTML/CSS 注入；角色序言唯一经 `SafeHtml` 净化渲染。
- 主控台与叙事状态更新均携带 `expected_version` 乐观锁版本号，遭遇 `409` 冲突时明确提示刷新而非静默覆盖。
- 全部按钮复用 `@/components/primitives/Button`，严禁裸原生 `<button>` 与静态 `style={{` 内联样式。
