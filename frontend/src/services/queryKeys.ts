/**
 * C 端 TanStack Query 统一缓存键工厂，消除跨页面与抽屉的硬编码 queryKey 拼写漂移。
 *
 * @example
 * useQuery({ queryKey: queryKeys.health(), queryFn: ({ signal }) => fetchHealth(signal) })
 */
export const queryKeys = {
  health: () => ['system', 'health'] as const,
  ready: () => ['system', 'ready'] as const,
  characters: (params?: Record<string, unknown>) =>
    params ? (['characters', params] as const) : (['characters'] as const),
  character: (characterId: string) => ['character', characterId] as const,
  sessions: () => ['sessions'] as const,
  sessionMessages: (sessionId: string) => ['session-messages', sessionId] as const,
  worldbooks: () => ['worldbooks'] as const,
  presets: () => ['presets'] as const,
  wallet: () => ['wallet'] as const,
} as const
