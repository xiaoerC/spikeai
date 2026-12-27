import { http, triggerBlobDownload, withIdempotencyHeader } from '@/services/http'
import type { ApiSchema, operations } from '@/types/api'
import { createIdempotencyKey } from '@/utils/idempotency'

export type CharacterListQuery = NonNullable<operations['list_characters_api_v1_characters_get']['parameters']['query']>

export type CharacterCommentListQuery = NonNullable<
  operations['list_character_comments_api_v1_characters__character_id__comments_get']['parameters']['query']
>

export type CharacterExportQuery = NonNullable<
  operations['export_character_card_api_v1_characters__character_id__export_get']['parameters']['query']
>

function buildCharacterQueryParams(params?: CharacterListQuery): URLSearchParams {
  const search = new URLSearchParams()
  if (!params) return search

  if (params.keyword?.trim()) search.set('keyword', params.keyword.trim())
  if (params.category?.trim()) search.set('category', params.category.trim())
  if (params.is_nsfw !== undefined && params.is_nsfw !== null) search.set('is_nsfw', String(params.is_nsfw))
  if (params.sort) search.set('sort', params.sort)
  if (params.creator_id) search.set('creator_id', params.creator_id)
  if (params.creator_name?.trim()) search.set('creator_name', params.creator_name.trim())
  if (params.character_id) search.set('character_id', params.character_id)
  if (params.only_following) search.set('only_following', 'true')
  if (params.only_favorited) search.set('only_favorited', 'true')
  if (params.mine) search.set('mine', 'true')
  if (params.page !== undefined) search.set('page', String(params.page))
  if (params.page_size !== undefined) search.set('page_size', String(params.page_size))

  for (const tag of params.include_tags ?? []) {
    if (tag.trim()) search.append('include_tags', tag.trim())
  }
  for (const tag of params.exclude_tags ?? []) {
    if (tag.trim()) search.append('exclude_tags', tag.trim())
  }
  return search
}

/** 获取角色广场剧情/绅士分区计数与热门标签摘要（`GET /api/v1/characters/summary`）。 */
export async function fetchCharacterMarketSummary(
  signal?: AbortSignal,
): Promise<ApiSchema<'CharacterMarketSummaryData'>> {
  const response = await http.get<ApiSchema<'CharacterMarketSummaryData'>>('/characters/summary', { signal })
  return response.data
}

/** 分页检索角色市场或本人创作者工坊（重复键序列化 `include_tags`/`exclude_tags` 适配 FastAPI）。 */
export async function fetchCharacters(
  params?: CharacterListQuery,
  signal?: AbortSignal,
): Promise<ApiSchema<'PaginatedData_CharacterListItem_'>> {
  const response = await http.get<ApiSchema<'PaginatedData_CharacterListItem_'>>('/characters', {
    params: buildCharacterQueryParams(params),
    signal,
  })
  return response.data
}

/** 获取角色卡详情、统计指标、真实创作者粉丝数与当前用户互动态。 */
export async function fetchCharacterDetail(
  characterId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'CharacterDetailData'>> {
  const response = await http.get<ApiSchema<'CharacterDetailData'>>(`/characters/${characterId}`, { signal })
  return response.data
}

/** 创作者新建角色卡（`POST /api/v1/characters`）。 */
export async function createCharacter(
  payload: ApiSchema<'CharacterCreateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'CharacterDetailData'>> {
  const response = await http.post<ApiSchema<'CharacterDetailData'>>('/characters', payload, { signal })
  return response.data
}

/** 创作者更新自有角色卡（`PUT /api/v1/characters/{character_id}`）。 */
export async function updateCharacter(
  characterId: string,
  payload: ApiSchema<'CharacterUpdateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'CharacterDetailData'>> {
  const response = await http.put<ApiSchema<'CharacterDetailData'>>(`/characters/${characterId}`, payload, {
    signal,
  })
  return response.data
}

/** 切换自有角色卡状态（`draft` / `published` / `private`）。 */
export async function updateCharacterStatus(
  characterId: string,
  payload: ApiSchema<'CharacterStatusUpdateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'CharacterDetailData'>> {
  const response = await http.patch<ApiSchema<'CharacterDetailData'>>(`/characters/${characterId}/status`, payload, {
    signal,
  })
  return response.data
}

/** 软删除自有角色卡（`DELETE /api/v1/characters/{character_id}`）。 */
export async function deleteCharacter(
  characterId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'CharacterDeleteData'>> {
  const response = await http.delete<ApiSchema<'CharacterDeleteData'>>(`/characters/${characterId}`, { signal })
  return response.data
}

/** 上传 SillyTavern V2/V3 PNG 或 JSON 文件导入角色卡及单轨世界书。 */
export async function importCharacterCardFile(
  file: File,
  options?: { category?: string; status?: 'draft' | 'published' | 'private'; isNsfw?: boolean },
  signal?: AbortSignal,
): Promise<ApiSchema<'CharacterImportData'>> {
  const formData = new FormData()
  formData.append('file', file)
  if (options?.category) formData.append('category', options.category)
  if (options?.status) formData.append('status', options.status)
  if (options?.isNsfw !== undefined) formData.append('is_nsfw', String(options.isNsfw))

  const response = await http.post<ApiSchema<'CharacterImportData'>>('/characters/import', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    signal,
  })
  return response.data
}

/** 导出 SillyTavern V2/V3 PNG 或 JSON 角色卡并触发浏览器下载。 */
export async function exportCharacterCardFile(
  characterId: string,
  characterName: string,
  query?: CharacterExportQuery,
  signal?: AbortSignal,
): Promise<void> {
  const format = query?.format ?? 'png'
  const spec = query?.spec ?? 'v3'
  const response = await http.get<Blob>(`/characters/${characterId}/export`, {
    params: { format, spec },
    responseType: 'blob',
    signal,
  })
  const safeName = characterName.replace(/[\\/:*?"<>|]/g, '_').trim() || 'character'
  triggerBlobDownload(response.data, `${safeName}_${spec}.${format}`)
}

/** 生成经后端全字段转义的安全序言 HTML 预览片段。 */
export async function previewCharacterPrologue(
  payload: ApiSchema<'ProloguePreviewRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'ProloguePreviewData'>> {
  const response = await http.post<ApiSchema<'ProloguePreviewData'>>('/characters/prologue/preview', payload, {
    signal,
  })
  return response.data
}

/** 切换角色点赞状态。 */
export async function toggleCharacterLike(
  characterId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'ToggleLikeData'>> {
  const response = await http.post<ApiSchema<'ToggleLikeData'>>(`/characters/${characterId}/like`, undefined, {
    signal,
  })
  return response.data
}

/** 切换角色收藏状态。 */
export async function toggleCharacterFavorite(
  characterId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'ToggleFavoriteData'>> {
  const response = await http.post<ApiSchema<'ToggleFavoriteData'>>(`/characters/${characterId}/favorite`, undefined, {
    signal,
  })
  return response.data
}

/** 提交或更新 1-5 星角色评分。 */
export async function rateCharacter(
  characterId: string,
  payload: ApiSchema<'RateCharacterRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'RateCharacterData'>> {
  const response = await http.post<ApiSchema<'RateCharacterData'>>(`/characters/${characterId}/rate`, payload, {
    signal,
  })
  return response.data
}

/** 切换关注创作者状态（禁止关注自己）。 */
export async function toggleFollowCreator(
  creatorId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'ToggleFollowData'>> {
  const response = await http.post<ApiSchema<'ToggleFollowData'>>(
    `/characters/creators/${creatorId}/follow`,
    undefined,
    { signal },
  )
  return response.data
}

/** 分页查询角色评论列表（支持最新/最早排序）。 */
export async function fetchCharacterComments(
  characterId: string,
  params?: CharacterCommentListQuery,
  signal?: AbortSignal,
): Promise<ApiSchema<'PaginatedData_CharacterCommentData_'>> {
  const response = await http.get<ApiSchema<'PaginatedData_CharacterCommentData_'>>(
    `/characters/${characterId}/comments`,
    { params, signal },
  )
  return response.data
}

/** 查询角色卡真实打赏排行榜（`GET /api/v1/characters/{character_id}/tips`）。 */
export async function fetchCharacterTipLeaderboard(
  characterId: string,
  limit = 10,
  signal?: AbortSignal,
): Promise<ApiSchema<'CharacterTipLeaderboardData'>> {
  const response = await http.get<ApiSchema<'CharacterTipLeaderboardData'>>(`/characters/${characterId}/tips`, {
    params: { limit },
    signal,
  })
  return response.data
}

/** 发表角色评论或楼中楼回复。 */
export async function createCharacterComment(
  characterId: string,
  payload: ApiSchema<'CharacterCommentCreateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'CharacterCommentData'>> {
  const response = await http.post<ApiSchema<'CharacterCommentData'>>(`/characters/${characterId}/comments`, payload, {
    signal,
  })
  return response.data
}

/** 删除角色评论（仅评论作者或角色创作者可执行）。 */
export async function deleteCharacterComment(
  characterId: string,
  commentId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'CharacterCommentDeleteData'>> {
  const response = await http.delete<ApiSchema<'CharacterCommentDeleteData'>>(
    `/characters/${characterId}/comments/${commentId}`,
    { signal },
  )
  return response.data
}

/** 打赏角色创作者（强校验 `Idempotency-Key`，后端执行 90/10 升序双锁分成）。 */
export async function tipCharacterCreator(
  characterId: string,
  payload: ApiSchema<'CharacterTipRequest'>,
  idempotencyKey?: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'CharacterTipData'>> {
  const key = idempotencyKey ?? createIdempotencyKey('tip')
  const response = await http.post<ApiSchema<'CharacterTipData'>>(`/characters/${characterId}/tip`, payload, {
    headers: withIdempotencyHeader(key),
    signal,
  })
  return response.data
}
