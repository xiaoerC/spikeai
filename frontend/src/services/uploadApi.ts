import { http } from '@/services/http'
import type { ApiSchema } from '@/types/api'

export type UploadImageFolder = 'avatars' | 'banners' | 'cards' | 'chat'

/**
 * 经由后端流式对象存储代理上传安全图片（仅支持 PNG/JPEG/WEBP）。
 * 严禁浏览器直连对象存储，返回受控代理 URL `/api/v1/upload/files/...`。
 */
export async function uploadImageFile(
  file: File,
  folder: UploadImageFolder = 'avatars',
  signal?: AbortSignal,
): Promise<ApiSchema<'UploadImageData'>> {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('folder', folder)

  const response = await http.post<ApiSchema<'UploadImageData'>>('/upload/image', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    signal,
  })
  return response.data
}
