/**
 * C 端 TanStack Query 统一缓存键工厂，消除跨页面与抽屉的硬编码 queryKey 拼写漂移。
 */
export const queryKeys = {
  health: () => ['system', 'health'] as const,
  ready: () => ['system', 'ready'] as const,
  me: () => ['auth', 'me'] as const,
  myInvites: () => ['user', 'invites'] as const,
  wallet: () => ['wallet', 'balance'] as const,
  walletTransactions: (params?: Record<string, unknown>) =>
    params ? (['wallet', 'transactions', params] as const) : (['wallet', 'transactions'] as const),
  characterMarketSummary: () => ['characters', 'summary'] as const,
  characters: (params?: Record<string, unknown>) =>
    params ? (['characters', 'list', params] as const) : (['characters', 'list'] as const),
  myCharacters: (params?: Record<string, unknown>) =>
    params ? (['characters', 'mine', params] as const) : (['characters', 'mine'] as const),
  character: (characterId: string) => ['characters', 'detail', characterId] as const,
  characterTips: (characterId: string) => ['characters', 'tips', characterId] as const,
  characterComments: (characterId: string, page?: number, sort?: string) =>
    page !== undefined
      ? (['characters', 'comments', characterId, page, sort ?? 'latest'] as const)
      : (['characters', 'comments', characterId] as const),
  sessionActivity: () => ['chat', 'sessions', 'activity'] as const,
  sessions: (params?: Record<string, unknown>) =>
    params ? (['chat', 'sessions', params] as const) : (['chat', 'sessions'] as const),
  sessionDetail: (sessionId: string) => ['chat', 'session', sessionId] as const,
  sessionMessages: (sessionId: string, branchId?: string | null) =>
    branchId ? (['chat', 'messages', sessionId, branchId] as const) : (['chat', 'messages', sessionId] as const),
  sessionTree: (sessionId: string) => ['chat', 'tree', sessionId] as const,
  controlPanel: (sessionId: string) => ['chat', 'control-panel', sessionId] as const,
  narrativeState: (sessionId: string) => ['chat', 'narrative-state', sessionId] as const,
  worldbooks: (params?: Record<string, unknown>) =>
    params ? (['worldbooks', 'list', params] as const) : (['worldbooks', 'list'] as const),
  worldbookDetail: (worldbookId: string) => ['worldbooks', 'detail', worldbookId] as const,
  mods: (params?: Record<string, unknown>) =>
    params ? (['mods', 'list', params] as const) : (['mods', 'list'] as const),
  activeMods: () => ['mods', 'active'] as const,
  presets: () => ['tavern', 'presets'] as const,
  publicSystemPresets: () => ['community', 'presets'] as const,
  leaderboards: (period?: string) =>
    period ? (['community', 'leaderboards', period] as const) : (['community', 'leaderboards'] as const),
  creatorProfile: (creatorId: string) => ['community', 'creator', creatorId] as const,
  tagsDirectory: () => ['community', 'tags'] as const,
  llmModels: () => ['llm', 'models'] as const,
  ttsVoices: () => ['tts', 'voices'] as const,
} as const
