---
name: react-tailwind-habits
description: SpikeAI v2 C 端 React 19 + Tailwind CSS v4 工程习惯：@layer 声明顺序、Flex/Grid 与 gap 主导间距、@container 容器查询、特性目录内聚、零孤儿文件与单组件 <= 450 行预算。仅在处理 frontend/ 目录代码时生效。
---

# C 端 React 19 + Tailwind CSS v4 工程习惯

本规范仅适用于 `frontend/` 代码。

---

## 一、 Tailwind CSS v4 `@layer` 与样式治理

1. 全局样式入口 `src/styles/index.css` 首行固定显式声明层序：
   ```css
   @layer theme, base, components, utilities;
   ```
2. 所有色彩、圆角、阴影与字阶均收敛至 `@theme` 与 `--naro-*` CSS 变量中；能用 Tailwind v4 工具类解决的样式严禁手写平行 CSS 文件或内联 `style={{...}}`。
3. 严禁使用历史遗留的 UnoCSS 语法或 Vue 作用域样式写法。

---

## 二、 现代布局、Gap 间距与 `@container`

1. **Flexbox 与 Grid 主导排版**：严禁使用 `float`、`table-cell` 拼布局；多栏弹性布局必须给滚动容器加 `min-w-0` / `min-h-0` 与 `minmax(0, 1fr)` 防止长文本或代码块撑破列宽。
2. **Gap 统管兄弟间距**：兄弟元素间距一律由父容器通过 `gap-*` 控制，严禁在子元素上散落 `mt-*` / `mr-*` 等 Ad-hoc 外边距。
3. **容器查询优先 (`@container`)**：可复用业务卡片（如 3:4 角色海报卡、世界书条目卡、Inspector 子面板）优先使用 Tailwind v4 `@container` / `@sm:` / `@md:` 响应父容器宽度，而不是强耦合全局视口断点。

---

## 三、 React 19 组件组织、特性内聚与行数预算

1. **按业务特性就近内聚**：
   * 页面私有组件、Hooks 与局部类型存放在 `src/features/<domain>/`（或 `src/views/<feature>/components/`）；
   * `src/components/ui/` 仅放置无业务耦合的基础交互原语（`Button`、`Modal`、`Drawer`、`Tabs`、`Toast`、`SandboxFrame`）；
   * 仅当某组件被 `>= 2` 个独立业务域复用时才允许升格至 `src/components/common/`。
2. **单组件行数硬预算**：
   * 单个 `.tsx` 组件建议控制在 **`<= 450` 行**（硬上限 `500` 行）；预估超限时立即拆分为 `Container + SubPanel + custom hook`；
   * 禁止在 JSX 中塞入复杂数据转换逻辑，复杂派生计算使用纯辅助函数或按需抽离 Hook。
3. **零孤儿文件与清理纪律**：
   * 废弃组件、未使用 Hook 与临时实验文件必须立即删除，确保 `scripts/gates.py hygiene` 零孤儿文件；
   * 源码注释仅写现态契约与约束原因，严禁写入日期日记或旧方案对比。
