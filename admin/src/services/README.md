# `admin/src/services` 目录契约

## 概述

管理后台强类型网络通信层、TanStack Query 客户端单例与统一缓存键工厂目录。

## 接口契约

- `[http.ts:http]`: Axios 实例、Bearer 令牌注入、`ApiResponseEnvelope` 解包（`code !== 0` 拒绝为 `[http.ts:ApiBusinessError]`）、401 回调钩子与 `[http.ts:fetchHealth]` / `[http.ts:fetchReady]` 系统探针接口。
- `[queryClient.ts:appQueryClient]`: 全局 TanStack Query v5 客户端单例与 `[queryClient.ts:clearAppQueryCache]` 缓存清理函数。
- `[queryKeys.ts:queryKeys]`: 管理台统一缓存键工厂。

## 核心不变量

- 业务非零返回码或网络错误必须显式拒绝 Promise，严禁吞错返回假成功。
- 探针与业务查询均透传 `AbortSignal`。

## 副作用

- 发起经由 `/api/v1` 代理的 HTTP 请求，在 401 时清理内存令牌并触发鉴权失效回调。

## 验证方式

- `pnpm --filter @spikeai/admin run typecheck`
- `pnpm --filter @spikeai/admin run check:biome`
