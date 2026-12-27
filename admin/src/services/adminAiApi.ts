import { http } from '@/services/http'
import type { ApiSchema } from '@/types/api'

/** 查询全部加密 LLM 渠道（仅回显脱敏掩码，`GET /api/v1/admin/llm/providers`）。 */
export async function fetchAdminLLMProviders(signal?: AbortSignal): Promise<ApiSchema<'AdminLLMProviderOut'>[]> {
  const response = await http.get<ApiSchema<'AdminLLMProviderOut'>[]>('/admin/llm/providers', { signal })
  return response.data
}

/** 新建加密 LLM 渠道（经 `network_guard` 防 SSRF 与 `MultiFernet` 加密落库）。 */
export async function createAdminLLMProvider(
  payload: ApiSchema<'AdminLLMProviderCreateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminLLMProviderOut'>> {
  const response = await http.post<ApiSchema<'AdminLLMProviderOut'>>('/admin/llm/providers', payload, { signal })
  return response.data
}

/** 更新加密 LLM 渠道（API Key 留空保持原密文不变）。 */
export async function updateAdminLLMProvider(
  providerId: string,
  payload: ApiSchema<'AdminLLMProviderUpdateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminLLMProviderOut'>> {
  const response = await http.put<ApiSchema<'AdminLLMProviderOut'>>(`/admin/llm/providers/${providerId}`, payload, {
    signal,
  })
  return response.data
}

/** 删除 LLM 渠道（`DELETE /api/v1/admin/llm/providers/{provider_id}`）。 */
export async function deleteAdminLLMProvider(
  providerId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminOpsActionAck'>> {
  const response = await http.delete<ApiSchema<'AdminOpsActionAck'>>(`/admin/llm/providers/${providerId}`, { signal })
  return response.data
}

/** 执行全站渠道 MultiFernet 密钥无停机轮换（`POST /api/v1/admin/llm/providers/rotate-keys`）。 */
export async function rotateAdminLLMProviderKeys(signal?: AbortSignal): Promise<ApiSchema<'AdminLLMKeyRotationOut'>> {
  const response = await http.post<ApiSchema<'AdminLLMKeyRotationOut'>>('/admin/llm/providers/rotate-keys', undefined, {
    signal,
  })
  return response.data
}

/** 仅向数据库已存基址发起安全连通性探活（`POST /api/v1/admin/llm/providers/{provider_id}/probe`）。 */
export async function probeAdminLLMProvider(
  providerId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminLLMProbeOut'>> {
  const response = await http.post<ApiSchema<'AdminLLMProbeOut'>>(
    `/admin/llm/providers/${providerId}/probe`,
    undefined,
    { signal },
  )
  return response.data
}

/** 查询规范化模型目录（`GET /api/v1/admin/llm/models`）。 */
export async function fetchAdminLLMModels(
  params?: { provider_id?: string; is_enabled?: boolean; is_public?: boolean },
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminLLMModelOut'>[]> {
  const response = await http.get<ApiSchema<'AdminLLMModelOut'>[]>('/admin/llm/models', { params, signal })
  return response.data
}

/** 新建规范化模型条目（`POST /api/v1/admin/llm/models`）。 */
export async function createAdminLLMModel(
  payload: ApiSchema<'AdminLLMModelCreateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminLLMModelOut'>> {
  const response = await http.post<ApiSchema<'AdminLLMModelOut'>>('/admin/llm/models', payload, { signal })
  return response.data
}

/** 更新规范化模型配置（`PUT /api/v1/admin/llm/models/{model_id}`）。 */
export async function updateAdminLLMModel(
  modelId: string,
  payload: ApiSchema<'AdminLLMModelUpdateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminLLMModelOut'>> {
  const response = await http.put<ApiSchema<'AdminLLMModelOut'>>(`/admin/llm/models/${modelId}`, payload, { signal })
  return response.data
}

/** 删除模型配置（`DELETE /api/v1/admin/llm/models/{model_id}`）。 */
export async function deleteAdminLLMModel(
  modelId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminOpsActionAck'>> {
  const response = await http.delete<ApiSchema<'AdminOpsActionAck'>>(`/admin/llm/models/${modelId}`, { signal })
  return response.data
}

/** 发起后台真实模型单轮对话沙箱测试（`POST /api/v1/admin/llm/sandbox/chat`）。 */
export async function runAdminLLMSandboxChat(
  payload: ApiSchema<'AdminLLMSandboxChatRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminLLMSandboxChatOut'>> {
  const response = await http.post<ApiSchema<'AdminLLMSandboxChatOut'>>('/admin/llm/sandbox/chat', payload, { signal })
  return response.data
}

/** 查询系统级酒馆预设列表（`GET /api/v1/admin/tavern/presets`）。 */
export async function fetchAdminTavernPresets(signal?: AbortSignal): Promise<ApiSchema<'AdminTavernPresetOut'>[]> {
  const response = await http.get<ApiSchema<'AdminTavernPresetOut'>[]>('/admin/tavern/presets', { signal })
  return response.data
}

/** 新建系统级酒馆预设（`POST /api/v1/admin/tavern/presets`）。 */
export async function createAdminTavernPreset(
  payload: ApiSchema<'AdminTavernPresetCreateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminTavernPresetOut'>> {
  const response = await http.post<ApiSchema<'AdminTavernPresetOut'>>('/admin/tavern/presets', payload, { signal })
  return response.data
}

/** 更新系统级酒馆预设（`PUT /api/v1/admin/tavern/presets/{preset_id}`）。 */
export async function updateAdminTavernPreset(
  presetId: string,
  payload: ApiSchema<'AdminTavernPresetUpdateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminTavernPresetOut'>> {
  const response = await http.put<ApiSchema<'AdminTavernPresetOut'>>(`/admin/tavern/presets/${presetId}`, payload, {
    signal,
  })
  return response.data
}

/** 删除系统级酒馆预设（`DELETE /api/v1/admin/tavern/presets/{preset_id}`）。 */
export async function deleteAdminTavernPreset(
  presetId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminOpsActionAck'>> {
  const response = await http.delete<ApiSchema<'AdminOpsActionAck'>>(`/admin/tavern/presets/${presetId}`, { signal })
  return response.data
}

/** 在 0.2s 超时保护沙箱中验证正则脚本（`POST /api/v1/admin/tavern/regex/sandbox`）。 */
export async function runAdminRegexSandbox(
  payload: ApiSchema<'AdminRegexSandboxRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminRegexSandboxOut'>> {
  const response = await http.post<ApiSchema<'AdminRegexSandboxOut'>>('/admin/tavern/regex/sandbox', payload, {
    signal,
  })
  return response.data
}

/** 分页查询全站单轨世界书清单（`GET /api/v1/admin/tavern/worldbooks`）。 */
export async function fetchAdminWorldBooks(
  params?: { page?: number; page_size?: number; keyword?: string; is_public?: boolean },
  signal?: AbortSignal,
): Promise<ApiSchema<'PaginatedData_AdminWorldBookItemOut_'>> {
  const response = await http.get<ApiSchema<'PaginatedData_AdminWorldBookItemOut_'>>('/admin/tavern/worldbooks', {
    params,
    signal,
  })
  return response.data
}

/** 调整世界书公开可见性并记审计日志（`PATCH /api/v1/admin/tavern/worldbooks/{worldbook_id}/visibility`）。 */
export async function updateAdminWorldBookVisibility(
  worldbookId: string,
  payload: ApiSchema<'AdminWorldBookVisibilityRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminWorldBookVisibilityOut'>> {
  const response = await http.patch<ApiSchema<'AdminWorldBookVisibilityOut'>>(
    `/admin/tavern/worldbooks/${worldbookId}/visibility`,
    payload,
    { signal },
  )
  return response.data
}
