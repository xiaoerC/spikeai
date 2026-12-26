import { QueryClient } from '@tanstack/react-query'

/**
 * C 端全局 TanStack Query v5 客户端实例。
 * 默认关闭窗口失焦重拉与自动重试，避免弱网环境下重复抖动。
 */
export const appQueryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: false,
      refetchOnWindowFocus: false,
      staleTime: 15_000,
    },
  },
})

/** 清空全局查询缓存（常用于登出或切换账号）。 */
export function clearAppQueryCache(): void {
  appQueryClient.clear()
}
