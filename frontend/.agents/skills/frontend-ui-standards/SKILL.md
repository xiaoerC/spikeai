---
name: frontend-ui-standards
description: SpikeAI v2 C 端前端 UI 合规硬铁律：零裸 <button>、零静态 style={{}}、零原生 alert/confirm/prompt、零写死 440px 视口壳、零无净化 dangerouslySetInnerHTML。仅在处理 frontend/ 目录代码时生效。
---

# C 端前端 UI 合规硬铁律 (Frontend UI Standards)

本规范仅适用于 `frontend/` 代码，所有红线均接入 `lint:ui` 与 Biome 自动化门禁强拦截。

---

## 铁律一：零裸原生 `<button>`
* 严禁在业务 `.tsx` 中直接编写裸原生 `<button ...>` 或用 `<div onClick>` / `<span onClick>` 充当交互按钮。
* 所有交互操作统一调用 `src/components/ui/` 封装的 `<Button>`（主 CTA 为纯白高对比变体，次操作为描边/幽灵变体，图标按钮必带 `aria-label`），确保焦点环、禁用态、防连击 `loading` 态与无障碍键盘交互一致。

## 铁律二：零静态内联 `style={{...}}`
* 样式一律通过 Tailwind CSS v4 工具类与 `--naro-*` 语义类表达，严禁在 JSX 中书写静态内联 `style={{ ... }}`。
* 确需运行期动态数值定位（如虚拟列表滚动偏移、进度宽度）时，通过受控 CSS 自定义属性或专用封装组件处理，禁止绕过 `lint:ui` 守卫。

## 铁律三：零原生浏览器弹窗 (`alert` / `confirm` / `prompt`)
* 严禁调用 `window.alert()`、`window.confirm()`、`window.prompt()`（Biome `noAlert` 设为 `error`）。
* 轻提示统一使用项目 Toast 通知系统；破坏性确认（删除会话、清空分支、撤销发布）统一使用 `<Modal>` 或移动端 `<Drawer>` 二次确认，并绑定异步提交加载态。

## 铁律四：零写死 `440px` 移动端假壳
* 严禁在全局壳层或页面根容器上写死 `max-w-[440px]`、`w-[440px]` 等硬编码窄屏手机壳尺寸。
* 页面必须严格遵循四断点自适应壳层（Mobile / Tablet / Desktop / Wide）；仅允许在聊天阅读列等文本流内部按阅读人体工学设置合理行宽（如 `max-w-3xl`）。

## 铁律五：零无净化 `dangerouslySetInnerHTML`
* 严禁将任何未净化的接口响应、用户输入或角色卡字段直接传入 `dangerouslySetInnerHTML`。
* 轻量富文本必须经统一封装的严格白名单 `DOMPurify.sanitize()` 处理；复杂 HTML 状态栏必须转交 `<SandboxFrame />`（无 `allow-same-origin` 的 `<iframe sandbox>` + 严格 CSP）隔离渲染。
