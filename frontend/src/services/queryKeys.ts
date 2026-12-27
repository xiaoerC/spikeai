/**
 * C 端 TanStack Query 统一缓存键工厂，消除跨页面与抽屉的硬编码 queryKey 拼写漂移。
 *
 * @example
 * useQuery({ queryKey: queryKeys.wallet(), queryFn: ({ signal }) => fetchWalletBalance(signal) })
 */
export const queryKeys = {
  health: () => ['system', 'health'] as const,
  ready: () => ['system', 'ready'] as const,
  me: () => ['auth', 'me'] as const,
  myInvites: () => ['user', 'invites'] as const,
  wallet: () => ['wallet', 'balance'] as const,
  walletTransactions: (params?: Record<string, unknown>) =>
    params ? (['wallet', 'transactions', params] as const) : (['wallet', 'transactions'] as const),
  characters: (params?: Record<string, unknown>) =>
    params ? (['characters', 'list', params] as const) : (['characters', 'list'] as const),
  myCharacters: (params?: Record<string, unknown>) =>
    params ? (['characters', 'mine', params] as const) : (['characters', 'mine'] as const),
  character: (characterId: string) => ['characters', 'detail', characterId] as const,
  characterComments: (characterId: string, page?: number) =>
    page !== undefined
      ? (['characters', 'comments', characterId, page] as const)
      : (['characters', 'comments', characterId] as const),
  sessions: (params?: Record<string, unknown>) =>
    params ? (['chat', 'sessions', params] as const) : (['chat', 'sessions'] as const),
  sessionDetail: (sessionId: string) => ['chat', 'session', sessionId] as const,
  sessionMessages: (sessionId: string) => ['chat', 'messages', sessionId] as const,
  worldbooks: () => ['worldbooks'] as const,
  presets: () => ['presets'] as const,
  llmModels: () => ['llm', 'models'] as const,
} as const
