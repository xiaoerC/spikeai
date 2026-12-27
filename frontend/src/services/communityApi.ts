import { http } from '@/services/http'
import type { ApiSchema, operations } from '@/types/api'

export type LeaderboardQuery = NonNullable<
  operations['get_community_leaderboards_api_v1_community_leaderboards_get']['parameters']['query']
>

/** 获取社区角色热度榜、畅聊榜与创作者榜（`GET /api/v1/community/leaderboards`）。 */
export async function fetchCommunityLeaderboards(
  params?: LeaderboardQuery,
  signal?: AbortSignal,
): Promise<ApiSchema<'CommunityLeaderboardsData'>> {
  const response = await http.get<ApiSchema<'CommunityLeaderboardsData'>>('/community/leaderboards', {
    params,
    signal,
  })
  return response.data
}

/** 获取创作者公开主页完整档案与已上架角色卡（`GET /api/v1/community/creators/{creator_id}`）。 */
export async function fetchCreatorPublicProfile(
  creatorId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'CreatorPublicProfileData'>> {
  const response = await http.get<ApiSchema<'CreatorPublicProfileData'>>(`/community/creators/${creatorId}`, {
    signal,
  })
  return response.data
}

/** 获取全站题材专题与热门标签全目录（`GET /api/v1/community/tags`）。 */
export async function fetchCommunityTagsDirectory(
  signal?: AbortSignal,
): Promise<ApiSchema<'CommunityTagsDirectoryData'>> {
  const response = await http.get<ApiSchema<'CommunityTagsDirectoryData'>>('/community/tags', { signal })
  return response.data
}

/** 公开浏览全站启用态系统酒馆预设（`GET /api/v1/community/presets`）。 */
export async function fetchPublicSystemPresets(signal?: AbortSignal): Promise<ApiSchema<'PublicTavernPresetListData'>> {
  const response = await http.get<ApiSchema<'PublicTavernPresetListData'>>('/community/presets', { signal })
  return response.data
}
