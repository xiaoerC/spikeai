# `admin/src/services` 目录契约

## 概述

运营管理后台强类型 OpenAPI 网络客户端、TanStack Query 单例与缓存键工厂目录。

## 接口契约

- `[http.ts:http]`: Axios 实例、Admin Bearer 注入、`ApiResponseEnvelope` 解包、401 单飞刷新与回调、`[http.ts:withIdempotencyHeader]` 及系统探针。
- `[queryClient.ts:appQueryClient]`: 全局 TanStack Query v5 客户端单例与清理入口。
- `[queryKeys.ts:queryKeys]`: 全站后台 9 大业务域缓存键工厂。
- `[adminAuthApi.ts:loginAdmin]`: 管理员登录、Refresh 轮换、登出、动态菜单与权限树拉取及自主改密客户端。
- `[adminRbacApi.ts:fetchDepartments]`: 组织部门树、权限目录、动态角色与管理员账号治理客户端。
- `[adminOpsApi.ts:fetchDashboardOverview]`: 运营大盘、C 端用户治理、角色审核、分支感知只读对话审计、财务流水/幂等调账/防重放冲正与只读审计日志客户端。
- `[adminAiApi.ts:fetchAdminLLMProviders]`: 加密 LLM 渠道 CRUD/轮换/探活/模型目录/实时沙箱与系统酒馆预设/安全正则/全站世界书监管客户端。
