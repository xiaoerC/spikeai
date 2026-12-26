---
name: react-flow-dag
description: SpikeAI v2 剧情分支拓扑画布规范：基于 @xyflow/react 与 dagre 的自适应有向无环图布局、节点/边状态高亮、大规模分支性能优化及右侧 Inspector 联动。仅在处理 frontend/ 目录代码时生效。
---

# `@xyflow/react` + `dagre` 剧情分支 DAG 画布规范

本规范仅适用于 `frontend/` 剧情分支拓扑视图与 Inspector 树面板。

---

## 一、 图模型与 `dagre` 自动确定性排版

1. **树数据结构映射**：
   * 每个消息节点映射为唯一 `Node`（`id = message.id`，携带 `role`、`preview`、`variantIndex`、`isActivePath`、`isStreaming`）；
   * 每条父子指针 `parent_id -> id` 映射为有向 `Edge`（当前激活路径边使用暖琥珀金 `--naro-accent-amber` 高亮，非激活分支使用低饱和度中性细线）。
2. **`dagre` 纯函数自动布局**：
   * 排版逻辑收敛为纯函数 `layoutDialogueDag(nodes, edges, direction = 'TB')`，严禁在渲染周期内直接突变传入数组；
   * 为节点声明固定视觉尺寸（如 `width: 220, height: 76`）参与 `dagre.layout(g)` 计算，避免测量抖动与重叠；
   * 布局完成后仅在节点集合拓扑变化时触发平滑 `fitView` 或 `setCenter` 聚焦至当前激活叶节点。

---

## 二、 性能与高频流式隔离

1. **禁止流式 Token 驱动画布重排**：DAG 画布仅订阅消息树结构（TanStack Query 缓存）与激活节点 ID，**严禁直接订阅高频打字机文本 `streamingText`**，防止每秒数十次触发布局重算。
2. **自定义节点稳定引用**：
   * `nodeTypes` 与 `edgeTypes` 必须定义在组件模块顶层或 `useMemo` 稳定引用中，严禁在渲染体内每次新建对象导致整图卸载重建；
   * 自定义节点使用 `React.memo` 包裹，卡片内部文本单行/双行截断并展示角色标识与变体计数。
3. **大规模分支控制**：分支节点超过 50 个时启用 `onlyRenderVisibleElements`，配合 `MiniMap` 与缩放控制条保持 60fps 拖拽与缩放流畅度。

---

## 三、 暗夜暖金视觉与 Inspector 联动

1. 画布背景采用深曜石网格点阵（`--naro-bg-surface` + 极低透明点阵），严禁保留默认刺眼浅灰画布背景。
2. 点击任意节点立即平滑切换当前会话活动分支路径（同步更新中栏阅读区消息链）；悬停或选中节点提供「从此节点分叉」「切换变体」快捷入口（使用项目统一 UI 按钮原语，零裸 `<button>`）。
3. 移动端在 Bottom Sheet 抽屉内展示画布时，容器必须显式指定确定高度并监听尺寸变化后调用 `fitView`，防止零高度空白画布。
