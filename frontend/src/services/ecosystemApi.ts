import { http, withIdempotencyHeader } from '@/services/http'
import type { ApiSchema } from '@/types/api'
import { createIdempotencyKey } from '@/utils/idempotency'

/** 分页查询可见单轨世界书（`GET /api/v1/worldbooks`）。 */
export async function fetchWorldBooks(
  params?: {
    scope?: 'mine' | 'public' | 'character'
    character_id?: string | null
    keyword?: string | null
    page?: number
    page_size?: number
  },
  signal?: AbortSignal,
): Promise<ApiSchema<'PaginatedData_WorldBookSummaryData_'>> {
  const response = await http.get<ApiSchema<'PaginatedData_WorldBookSummaryData_'>>('/worldbooks', {
    params,
    signal,
  })
  return response.data
}

/** 查询单轨世界书详情及全部词条（`GET /api/v1/worldbooks/{worldbook_id}`）。 */
export async function fetchWorldBookDetail(
  worldbookId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'WorldBookDetailData'>> {
  const response = await http.get<ApiSchema<'WorldBookDetailData'>>(`/worldbooks/${worldbookId}`, { signal })
  return response.data
}

/** 创建单轨世界书（`POST /api/v1/worldbooks`）。 */
export async function createWorldBook(
  payload: ApiSchema<'WorldBookCreateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'WorldBookDetailData'>> {
  const response = await http.post<ApiSchema<'WorldBookDetailData'>>('/worldbooks', payload, { signal })
  return response.data
}

/** 新增世界书词条（`POST /api/v1/worldbooks/{worldbook_id}/entries`）。 */
export async function createWorldBookEntry(
  worldbookId: string,
  payload: ApiSchema<'WorldBookEntryCreateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'WorldBookEntryData'>> {
  const response = await http.post<ApiSchema<'WorldBookEntryData'>>(`/worldbooks/${worldbookId}/entries`, payload, {
    signal,
  })
  return response.data
}

/** 更新世界书词条（`PUT /api/v1/worldbooks/{worldbook_id}/entries/{entry_id}`）。 */
export async function updateWorldBookEntry(
  worldbookId: string,
  entryId: string,
  payload: ApiSchema<'WorldBookEntryUpdateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'WorldBookEntryData'>> {
  const response = await http.put<ApiSchema<'WorldBookEntryData'>>(
    `/worldbooks/${worldbookId}/entries/${entryId}`,
    payload,
    { signal },
  )
  return response.data
}

/** 删除世界书词条（`DELETE /api/v1/worldbooks/{worldbook_id}/entries/{entry_id}`）。 */
export async function deleteWorldBookEntry(
  worldbookId: string,
  entryId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'WorldBookDeleteData'>> {
  const response = await http.delete<ApiSchema<'WorldBookDeleteData'>>(
    `/worldbooks/${worldbookId}/entries/${entryId}`,
    { signal },
  )
  return response.data
}

/** 调试单轨世界书混合召回（`POST /api/v1/worldbooks/{worldbook_id}/test-recall`）。 */
export async function testWorldBookRecall(
  worldbookId: string,
  payload: ApiSchema<'WorldBookTestRecallRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'WorldBookRecallResult'>> {
  const response = await http.post<ApiSchema<'WorldBookRecallResult'>>(
    `/worldbooks/${worldbookId}/test-recall`,
    payload,
    { signal },
  )
  return response.data
}

/** 分页查询 Mod 广场（`GET /api/v1/mods`）。 */
export async function fetchMods(
  params?: { category?: string | null; keyword?: string | null; mine?: boolean; page?: number; page_size?: number },
  signal?: AbortSignal,
): Promise<ApiSchema<'PaginatedData_ModItemData_'>> {
  const response = await http.get<ApiSchema<'PaginatedData_ModItemData_'>>('/mods', { params, signal })
  return response.data
}

/** 获取当前用户已激活 Mod 优先级矩阵与聚合补丁摘要（`GET /api/v1/mods/active/list`）。 */
export async function fetchActiveModMatrix(signal?: AbortSignal): Promise<ApiSchema<'ActiveModMatrixData'>> {
  const response = await http.get<ApiSchema<'ActiveModMatrixData'>>('/mods/active/list', { signal })
  return response.data
}

/** 购买付费 Mod（强制携带 `Idempotency-Key` 幂等键）。 */
export async function purchaseMod(
  modId: string,
  idempotencyKey?: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'ModPurchaseData'>> {
  const key = idempotencyKey ?? createIdempotencyKey('mod-buy')
  const response = await http.post<ApiSchema<'ModPurchaseData'>>(`/mods/${modId}/purchase`, undefined, {
    headers: withIdempotencyHeader(key),
    signal,
  })
  return response.data
}

/** 启用或停用指定 Mod（付费 Mod 后端强校验购买凭证）。 */
export async function activateMod(
  modId: string,
  payload: ApiSchema<'ModActivateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'UserActiveModItemData'>> {
  const response = await http.post<ApiSchema<'UserActiveModItemData'>>(`/mods/${modId}/activate`, payload, {
    signal,
  })
  return response.data
}

/** 批量重排激活 Mod 执行优先级矩阵（`PUT /api/v1/mods/active/reorder`）。 */
export async function reorderActiveMods(
  payload: ApiSchema<'ModReorderRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'ActiveModMatrixData'>> {
  const response = await http.put<ApiSchema<'ActiveModMatrixData'>>('/mods/active/reorder', payload, { signal })
  return response.data
}

/** 查询系统与本人全部可见酒馆预设（`GET /api/v1/tavern/presets`）。 */
export async function fetchTavernPresets(signal?: AbortSignal): Promise<ApiSchema<'TavernPresetListData'>> {
  const response = await http.get<ApiSchema<'TavernPresetListData'>>('/tavern/presets', { signal })
  return response.data
}

/** 创建个人酒馆预设（`POST /api/v1/tavern/presets`）。 */
export async function createTavernPreset(
  payload: ApiSchema<'TavernPresetCreateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'TavernPresetData'>> {
  const response = await http.post<ApiSchema<'TavernPresetData'>>('/tavern/presets', payload, { signal })
  return response.data
}

/** 更新个人酒馆预设（`PUT /api/v1/tavern/presets/{preset_id}`）。 */
export async function updateTavernPreset(
  presetId: string,
  payload: ApiSchema<'TavernPresetUpdateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'TavernPresetData'>> {
  const response = await http.put<ApiSchema<'TavernPresetData'>>(`/tavern/presets/${presetId}`, payload, {
    signal,
  })
  return response.data
}

/** 删除个人酒馆预设（`DELETE /api/v1/tavern/presets/{preset_id}`）。 */
export async function deleteTavernPreset(
  presetId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'TavernPresetDeleteData'>> {
  const response = await http.delete<ApiSchema<'TavernPresetDeleteData'>>(`/tavern/presets/${presetId}`, {
    signal,
  })
  return response.data
}

/** 在受控 0.2s 超时沙箱中测试安全正则脚本（`POST /api/v1/tavern/regex/test`）。 */
export async function testTavernRegex(
  payload: ApiSchema<'RegexTestRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'RegexTestResult'>> {
  const response = await http.post<ApiSchema<'RegexTestResult'>>('/tavern/regex/test', payload, { signal })
  return response.data
}
