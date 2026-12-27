# `admin/src/features/rbac` 目录契约

## 概述

管理后台动态 RBAC 权限与组织架构治理特性目录，覆盖多级组织部门、动态角色与权限树授权、只读权限目录检索及后台管理员账号治理。

## 接口契约

- `[RbacPage.tsx:RbacPage]`: 动态 RBAC 统一入口页，按当前管理员权限码 fail-closed 装配可见页签并在全无权时展示 403 提示卡片。
- `[DepartmentsTab.tsx:DepartmentsTab]`: 组织部门嵌套树管理面板，支持根/子部门创建、编辑与经二次确认的安全删除。
- `[RolesTab.tsx:RolesTab]`: 动态角色与权限树授权面板，内置角色禁删保护并在抽屉中以复选权限树绑定 `permission_ids`。
- `[PermissionsTab.tsx:PermissionsTab]`: 只读权限目录树面板，支持本地关键字与资源类型过滤及权限码一键复制。
- `[AdminUsersTab.tsx:AdminUsersTab]`: 管理员账号分页治理面板，支持多维筛选、创建/编辑角色分配及强密码规则重置密码。
