/**
 * 管理后台 TanStack Query 统一缓存键工厂。
 *
 * @example
 * useQuery({ queryKey: queryKeys.ready(), queryFn: ({ signal }) => fetchReady(signal) })
 */
export const queryKeys = {
  health: () => ['admin', 'health'] as const,
  ready: () => ['admin', 'ready'] as const,
  characters: (params?: Record<string, unknown>) =>
    params ? (['admin', 'characters', params] as const) : (['admin', 'characters'] as const),
  users: (params?: Record<string, unknown>) =>
    params ? (['admin', 'users', params] as const) : (['admin', 'users'] as const),
  walletLedger: (params?: Record<string, unknown>) =>
    params ? (['admin', 'wallet-ledger', params] as const) : (['admin', 'wallet-ledger'] as const),
  llmProviders: () => ['admin', 'llm-providers'] as const,
  auditLogs: (params?: Record<string, unknown>) =>
    params ? (['admin', 'audit-logs', params] as const) : (['admin', 'audit-logs'] as const),
} as const
