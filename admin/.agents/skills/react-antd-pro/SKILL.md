---
name: react-antd-pro
description: SpikeAI v2 运营管理后台 React 19 + Ant Design 5 工程范式：@ant-design/v5-patch-for-react-19 兼容补丁、<StyleProvider layer>、App.useApp()、动态 RBAC 守卫、密钥脱敏表单与审计日志检索范式。仅在处理 admin/ 目录代码时生效。
---

# React 19 + Ant Design 5 运营后台工程范式 (React AntD Pro)

本规范仅适用于 `admin/` 运营管理后台代码。

---

## 一、 React 19 + Ant Design 5 + Tailwind v4 初始化基线

1. `admin/src/main.tsx` **第一行**必须引入 React 19 兼容补丁：
   ```tsx
   import "@ant-design/v5-patch-for-react-19";
   ```
2. 应用根组件必须使用 `@ant-design/cssinjs` 的 `<StyleProvider layer>` 包裹 `<ConfigProvider>` 与 `<App>`，确保 Ant Design 5 样式落入 `@layer antd`，与 Tailwind CSS v4 `@layer utilities` 无优先级冲突：
   ```tsx
   <StyleProvider layer>
     <ConfigProvider locale={zhCN} theme={adminTheme}>
       <App>
         <RouterProvider router={router} />
       </App>
     </ConfigProvider>
   </StyleProvider>
   ```
3. **禁止静态方法调用**：严禁调用静态 `message.error()`、`Modal.confirm()` 或 `notification.open()`；组件内一律通过 `const { message, modal, notification } = App.useApp()` 触发反馈。

---

## 二、 动态 RBAC 路由与按钮级守卫

1. 后台权限集合由登录态接口动态下发并存储在 Admin 独立会话 Store（与 C 端完全隔离）；路由守卫与 `<PermissionGuard code="wallet:adjust">` 默认采用 **fail-closed**（缺少权限码即隐藏或拦截返回无权态，严禁前端硬编码角色名猜权限）。
2. 所有接口 DTO 类型唯一源自 `@spikeai/api-types`，列表分页与筛选条件统一由 TanStack Query v5 管理，请求参数与 URL 查询同步。

---

## 三、 表单、弹窗、敏感操作与密钥脱敏闭环

1. **防连击提交**：所有 `<Modal>` / `<Drawer>` 表单提交必须绑定异步 `confirmLoading` 或按钮 `loading` 态；请求失败时保留表单输入并用 `message.error` 明确展示后端错误码与原因，**严禁在未收到成功响应前关闭弹窗或伪造本地数据**。
2. **敏感操作强制二次确认 + 审计原因**：用户封禁、资金调账（增减星元/月华）、角色卡下架与模型渠道删除，必须经 `modal.confirm(...)` 二次确认并必填操作原因字段，随请求落入后端不可篡改审计日志。
3. **模型渠道密钥只写不回显**：渠道编辑抽屉仅展示后端返回的脱敏掩码（如 `sk-****1234`），密钥输入框默认留空表示保持原密文不变；绝不在前端状态缓存或控制台打印明文 API Key。

---

## 四、 数据表格与审计日志检索规范

1. 运营列表与高频审计流水优先使用 Ant Design `<Table>` 或 `@tanstack/react-table` 受控服务端分页（`page_size <= 200`），列值中 ID、时间戳、金额与 `X-Request-ID` 使用等宽或 `tabular-nums` 对齐。
2. 审计日志视图严格为只读检索台，严禁提供任何“编辑/删除审计记录”的入口或按钮。
