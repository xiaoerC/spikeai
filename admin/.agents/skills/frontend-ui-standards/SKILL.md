---
name: frontend-ui-standards
description: SpikeAI v2 运营后台 UI 合规硬铁律：零裸 <button>（全用 Ant Design <Button>）、闭合卡片边框、零静态 style={{}}、零原生 alert/confirm（全用 App.useApp()）与零无净化 dangerouslySetInnerHTML。仅在处理 admin/ 目录代码时生效。
---

# 运营后台 UI 合规硬铁律 (Frontend UI Standards)

本规范仅适用于 `admin/` 运营管理后台代码，所有红线由 `lint:ui` 与 Biome 门禁强制拦截。

---

## 铁律一：零裸原生 `<button>`
* 严禁在 `.tsx` 中手写原生 `<button ...>` 或用 `<div onClick>` 伪装按钮。
* 所有交互操作一律使用 Ant Design `<Button>`（页面唯一主 CTA 用 `type="primary"`，次操作用默认/描边按钮，表格行内操作用 `type="link"` 或 `type="text"`，危险操作显式声明 `danger`）。

## 铁律二：闭合卡片边框与清晰层级
* 运营看板、筛选区、数据表格与 Master-Detail 详情区必须拥有闭合完整的独立卡片容器边框与对称内边距，严禁无边框裸列表或残缺单边线；
* 卡片内不再嵌套带阴影的次级卡片，内部层级通过留白与极细分割线表达。

## 铁律三：零静态内联 `style={{...}}`
* 布局、间距与色彩全部使用 Tailwind CSS v4 工具类与语义类，严禁在 JSX 中书写静态内联 `style={{ ... }}`。
* Ant Design 组件的受控局部微调使用官方语义 `classNames` / `styles` 规范或封装样式类，严禁绕过 `lint:ui` 守卫。

## 铁律四：零原生弹窗与统一 `App.useApp()` 反馈
* 严禁调用 `window.alert()`、`window.confirm()`、`window.prompt()`（Biome `noAlert` 设为 `error`），亦禁止静态调用 `message.*` / `Modal.*`。
* 全部提示与二次确认统一经 `App.useApp()` 获取 `{ message, modal, notification }` 实例触发。

## 铁律五：零无净化 `dangerouslySetInnerHTML`
* 运营后台审核角色卡详情或富文本内容时，严禁直接无净化使用 `dangerouslySetInnerHTML` 渲染用户投稿 HTML；
* 预览文本统一默认纯文本转义展示，确需预览富文本片段时必须先经严格白名单 `DOMPurify.sanitize()` 净化或使用只读受控预览模式。
