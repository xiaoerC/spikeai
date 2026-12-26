---
name: react-tailwind-habits
description: SpikeAI v2 运营后台 React 19 + Tailwind CSS v4 工程习惯：@layer theme, base, antd, components, utilities 层序、Flex/Grid 与 gap 主导间距、特性目录内聚、零孤儿文件与单组件 <= 450 行预算。仅在处理 admin/ 目录代码时生效。
---

# 运营后台 React 19 + Tailwind CSS v4 工程习惯

本规范仅适用于 `admin/` 运营管理后台代码。

---

## 一、 Tailwind CSS v4 与 Ant Design 5 样式层序

1. 样式入口 `admin/src/styles/index.css` 首行必须固定声明 5 层顺序（`antd` 位于 `base` 之后、`components` 与 `utilities` 之前）：
   ```css
   @layer theme, base, antd, components, utilities;
   ```
2. 语义颜色与表面层级通过 `--admin-*` CSS 变量统一管理，并与 `ConfigProvider` 的 `theme.token` 同步，严禁深层覆盖 AntD 内部私有类名（`.ant-*`）。
3. 严禁使用历史遗留的 UnoCSS、SCSS 深层嵌套或 Element Plus 样式范式。

---

## 二、 现代布局、Gap 间距与数据密度

1. **Flexbox / Grid + Gap 主导**：所有工具栏、筛选区、统计概览与详情抽屉一律使用 Flex/Grid 布局并由父容器 `gap-*` 控制间距，严禁子元素堆叠散落 `margin`。
2. **4px 栅格与防溢出**：遵循 `4 / 8 / 12 / 16 / 20 / 24px` 间距韵律；分栏与表格容器必须加 `min-w-0` / `min-h-0` 防止宽表撑破页面主轴。
3. **数字与代码排版**：统计指标、余额、配额与分页总数统一启用 `tabular-nums`；UUID、权限码、模型 ID 与 `request_id` 使用等宽字体并配一键复制。

---

## 三、 特性内聚、零假页面与行数预算

1. 页面私有组件与查询 Hooks 就近收敛在 `admin/src/features/<domain>/`；跨业务域复用超过 2 处的组件再提炼至 `admin/src/components/`。
2. 单个 `.tsx` 组件严格控制在 **`<= 450` 行**（硬上限 `500` 行），超限时拆分为筛选条、表格列配置、编辑抽屉与提交 Hook。
3. 严禁编写无真实接口支撑的假 Mock 占位页面；废弃文件立即清理确保 `scripts/gates.py hygiene` 零孤儿文件；注释仅写现态契约，严禁日期日记或历史对比。
