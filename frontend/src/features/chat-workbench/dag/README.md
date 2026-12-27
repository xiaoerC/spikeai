# `frontend/src/features/chat-workbench/dag` 目录契约

## 概述

C 端对话工作台剧情分支 DAG 拓扑画布与分支时间轴管理模块，基于 `@xyflow/react` 与 `dagre` 实现确定性有向无环图布局、分支切换、任意节点分叉、内联重命名、归档恢复与受保护回溯截断。

## 接口契约

- `[dagLayout.ts:layoutStoryDag]`: 基于 `dagre` 的纯函数剧情拓扑排版引擎，导出固定节点尺寸 `[dagLayout.ts:DAG_NODE_WIDTH]`、`[dagLayout.ts:DAG_NODE_HEIGHT]` 与类型 `[dagLayout.ts:StoryFlowNode]`、`[dagLayout.ts:StoryFlowNodeData]`；保持输入不可变，区分激活暖金路径、虚线分叉边与中性非激活边。
- `[StoryDagNode.tsx:StoryDagNode]`: `React.memo` 暗夜暖金自定义节点卡片，按排版方向适配锚点，展示角色徽标、`HEAD` 标记、双行摘要与快捷操作按钮，并导出 `[StoryDagNode.tsx:StoryDagActionsContext]`。
- `[StoryDagCanvas.tsx:StoryDagCanvas]`: `@xyflow/react` 交互式 DAG 画布组件，内置深曜石点阵背景、自定义暗夜缩放/方向工具条、大拓扑（超过 50 节点）自动视口裁剪与容器尺寸监听自适应聚焦。
- `[BranchListSection.tsx:BranchListSection]`: 剧情分支时间轴清单子面板，展示活跃与已归档分支，承载分支切换、从叶节点分叉、内联重命名及归档恢复操作，并导出 `[BranchListSection.tsx:BRANCH_NAME_MAX_LEN]`。
- `[BranchManagerPanel.tsx:BranchManagerPanel]`: Inspector「分支树」完整管理面板，统筹「DAG 画布 / 分支列表」双视图切换，对接 `fetchSessionTree`、`switchSessionBranch`、`forkSessionBranch`、`updateSessionBranch` 与 `truncateSessionBranch`，变更后联动刷新会话与消息缓存。

## 核心不变量

- 画布严格只消费服务端 `StoryDagData` 拓扑缓存，严禁订阅流式打字机瞬态文本，杜绝高频重排。
- `STORY_DAG_NODE_TYPES` 在模块顶层稳定声明，自定义节点严格 `React.memo` 包裹。
- 全模块零裸 `<button>`、零静态 `style={{`、零原生 `alert`/`confirm`/`prompt`、零显式 `any`。
