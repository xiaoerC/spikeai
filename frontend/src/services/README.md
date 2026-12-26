# `frontend/src/services` 目录契约

## 概述

C 端前端网络通信、统一响应包络解包、TanStack Query 客户端与缓存键工厂目录。

## 接口契约

- `[http.ts:http]`: Axios 实例、Bearer 鉴权注入、`ApiResponseEnvelope` 解包（`code !== 0` 拒绝为 `[http.ts:ApiBusinessError]`）、401 钩子及 `[http.ts:fetchHealth]` / `[http.ts:fetchReady]` 连通探针。
- `[queryClient.ts:appQueryClient]`: 全局 TanStack Query v5 客户端单例与 `[queryClient.ts:clearAppQueryCache]` 清理方法。
- `[queryKeys.ts:queryKeys]`: 全站统一 TanStack Query 缓存键工厂，杜绝散落字符串漂移。

## 核心不变量

- 所有业务请求均返回强类型结果并支持 `AbortSignal` 取消。
- 响应 `code !== 0` 或网络异常必须显式抛出错误，禁止吞错返回假成功。

## 副作用

- 发起经由 `/api/v1` 代理的 HTTP 请求并在 401 时触发已注册的鉴权失效回调。

## 验证方式

- `pnpm --filter @spikeai/frontend run typecheck`
- `pnpm --filter @spikeai/frontend run check:biome`
