/** 管理后台 TanStack Query 统一缓存键工厂。 */
export const queryKeys = {
  health: () => ['admin', 'health'] as const,
  ready: () => ['admin', 'ready'] as const,
  me: () => ['admin', 'auth', 'me'] as const,
  dashboardOverview: () => ['admin', 'dashboard', 'overview'] as const,
  departments: () => ['admin', 'rbac', 'departments'] as const,
  permissions: () => ['admin', 'rbac', 'permissions'] as const,
  roles: () => ['admin', 'rbac', 'roles'] as const,
  adminUsers: (params?: Record<string, unknown>) =>
    params ? (['admin', 'rbac', 'users', params] as const) : (['admin', 'rbac', 'users'] as const),
  cUsers: (params?: Record<string, unknown>) =>
    params ? (['admin', 'c-users', params] as const) : (['admin', 'c-users'] as const),
  cUserDetail: (userId: string) => ['admin', 'c-users', 'detail', userId] as const,
  characters: (params?: Record<string, unknown>) =>
    params ? (['admin', 'characters', params] as const) : (['admin', 'characters'] as const),
  characterDetail: (characterId: string) => ['admin', 'characters', 'detail', characterId] as const,
  chatSessions: (params?: Record<string, unknown>) =>
    params ? (['admin', 'chats', 'sessions', params] as const) : (['admin', 'chats', 'sessions'] as const),
  chatTranscript: (sessionId: string, branchId?: string | null) =>
    branchId
      ? (['admin', 'chats', 'transcript', sessionId, branchId] as const)
      : (['admin', 'chats', 'transcript', sessionId] as const),
  walletLedger: (params?: Record<string, unknown>) =>
    params ? (['admin', 'finance', 'transactions', params] as const) : (['admin', 'finance', 'transactions'] as const),
  llmProviders: () => ['admin', 'llm', 'providers'] as const,
  llmModels: (params?: Record<string, unknown>) =>
    params ? (['admin', 'llm', 'models', params] as const) : (['admin', 'llm', 'models'] as const),
  tavernPresets: () => ['admin', 'tavern', 'presets'] as const,
  worldbooks: (params?: Record<string, unknown>) =>
    params ? (['admin', 'tavern', 'worldbooks', params] as const) : (['admin', 'tavern', 'worldbooks'] as const),
  auditLogs: (params?: Record<string, unknown>) =>
    params ? (['admin', 'audit', 'logs', params] as const) : (['admin', 'audit', 'logs'] as const),
} as const
