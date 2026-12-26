import { QueryClient } from '@tanstack/react-query'

/** 管理后台全局 TanStack Query v5 客户端实例。 */
export const appQueryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: false,
      refetchOnWindowFocus: false,
      staleTime: 15_000,
    },
  },
})

/** 清空管理后台查询缓存。 */
export function clearAppQueryCache(): void {
  appQueryClient.clear()
}
