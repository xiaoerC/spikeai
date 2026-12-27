import { Camera, Trash2, Upload } from 'lucide-react'
import { type ChangeEvent, type FormEvent, useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { AdaptiveSheet } from '@/components/primitives/AdaptiveSheet'
import { Button } from '@/components/primitives/Button'
import { FieldLabel, Input, Textarea } from '@/components/primitives/Input'
import { extractErrorMessage } from '@/services/http'
import { appQueryClient } from '@/services/queryClient'
import { queryKeys } from '@/services/queryKeys'
import { uploadImageFile } from '@/services/uploadApi'
import { updateMyProfile } from '@/services/userWalletApi'
import { useAuthStore } from '@/stores/authStore'
import type { ApiSchema } from '@/types/api'

const MAX_AVATAR_BYTES = 5 * 1024 * 1024
const ACCEPTED_AVATAR_TYPES = new Set(['image/png', 'image/jpeg', 'image/webp'])

export interface ProfileEditSheetProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  profile: ApiSchema<'UserProfileData'>
  onUpdated?: (updated: ApiSchema<'UserProfileData'>) => void
}

/**
 * 个人公开资料编辑抽屉：
 * 经由后端流式对象存储代理上传新头像，提交后同步刷新认证 Store 与 `queryKeys.me()` 缓存。
 */
export function ProfileEditSheet({ open, onOpenChange, profile, onUpdated }: ProfileEditSheetProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null)
  const [username, setUsername] = useState(profile.username)
  const [bio, setBio] = useState(profile.bio ?? '')
  const [avatarUrl, setAvatarUrl] = useState(profile.avatar_url ?? '')
  const [uploading, setUploading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')

  useEffect(() => {
    if (open) {
      setUsername(profile.username)
      setBio(profile.bio ?? '')
      setAvatarUrl(profile.avatar_url ?? '')
      setErrorMsg('')
    }
  }, [open, profile.avatar_url, profile.bio, profile.username])

  const handleTriggerFileSelect = () => {
    fileInputRef.current?.click()
  }

  const handleAvatarFileChange = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return

    if (!ACCEPTED_AVATAR_TYPES.has(file.type)) {
      setErrorMsg('头像仅支持 PNG、JPEG 或 WEBP 格式图片')
      return
    }
    if (file.size > MAX_AVATAR_BYTES) {
      setErrorMsg('头像图片大小不能超过 5 MB')
      return
    }

    setErrorMsg('')
    setUploading(true)
    try {
      const uploaded = await uploadImageFile(file, 'avatars')
      setAvatarUrl(uploaded.url)
      toast.success('头像已上传，点击保存资料后生效')
    } catch (err) {
      const msg = extractErrorMessage(err, '头像上传失败，请稍后重试')
      setErrorMsg(msg)
      toast.error(msg)
    } finally {
      setUploading(false)
    }
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setErrorMsg('')

    const trimmedName = username.trim()
    if (trimmedName.length < 2 || trimmedName.length > 64) {
      setErrorMsg('展示昵称长度需为 2 至 64 个字符')
      return
    }
    const trimmedBio = bio.trim()
    if (trimmedBio.length > 500) {
      setErrorMsg('个人简介最多支持 500 个字符')
      return
    }

    setSaving(true)
    try {
      const updated = await updateMyProfile({
        username: trimmedName,
        bio: trimmedBio,
        avatar_url: avatarUrl.trim(),
      })
      useAuthStore.getState().setUser(updated)
      appQueryClient.setQueryData(queryKeys.me(), updated)
      await appQueryClient.invalidateQueries({ queryKey: queryKeys.me() })
      toast.success('个人资料已保存')
      onUpdated?.(updated)
      onOpenChange(false)
    } catch (err) {
      const msg = extractErrorMessage(err, '保存个人资料失败，请检查输入')
      setErrorMsg(msg)
      toast.error(msg)
    } finally {
      setSaving(false)
    }
  }

  const avatarFallbackChar = (username.trim() || profile.username || 'N').slice(0, 1).toUpperCase()

  return (
    <AdaptiveSheet
      open={open}
      onOpenChange={onOpenChange}
      title="编辑个人资料"
      description="自定义你的叙梦展示头像、昵称与个人简介，修改将在全站实时同步。"
      desktopVariant="drawer"
    >
      <form onSubmit={handleSubmit} className="flex flex-col gap-5" noValidate>
        <div className="flex items-center gap-4 rounded-2xl border border-white/[0.08] bg-white/[0.02] p-4">
          <div className="relative flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-2xl border border-amber-400/30 bg-[var(--naro-amber-soft)] text-xl font-semibold text-[var(--naro-amber-bright)]">
            {avatarUrl ? (
              <img src={avatarUrl} alt="当前头像预览" className="h-full w-full object-cover" />
            ) : (
              <span aria-hidden="true">{avatarFallbackChar}</span>
            )}
          </div>

          <div className="flex min-w-0 flex-1 flex-col gap-2">
            <div className="flex items-center gap-1.5 text-xs font-medium text-[var(--naro-text)]">
              <Camera className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />
              <span>头像设置</span>
            </div>
            <p className="m-0 text-[11px] leading-relaxed text-[var(--naro-text-muted)]">
              支持 PNG / JPG / WEBP，单张不超过 5 MB。
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <input
                ref={fileInputRef}
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={(e) => {
                  void handleAvatarFileChange(e)
                }}
                className="hidden"
                aria-label="选择头像图片"
              />
              <Button variant="ghost" size="sm" loading={uploading} disabled={saving} onClick={handleTriggerFileSelect}>
                <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                上传新头像
              </Button>
              {avatarUrl ? (
                <Button variant="subtle" size="sm" disabled={uploading || saving} onClick={() => setAvatarUrl('')}>
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  移除
                </Button>
              ) : null}
            </div>
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <FieldLabel htmlFor="profile-edit-username" required hint={`${username.trim().length}/64`}>
            展示昵称
          </FieldLabel>
          <Input
            id="profile-edit-username"
            type="text"
            maxLength={64}
            placeholder="输入 2-64 字的笔名或称呼"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            disabled={saving}
          />
        </div>

        <div className="flex flex-col gap-1.5">
          <FieldLabel htmlFor="profile-edit-bio" hint={`${bio.length}/500`}>
            个人简介
          </FieldLabel>
          <Textarea
            id="profile-edit-bio"
            rows={4}
            maxLength={500}
            placeholder="介绍你偏爱的题材、世界观或创作方向..."
            value={bio}
            onChange={(e) => setBio(e.target.value)}
            disabled={saving}
          />
        </div>

        {errorMsg ? (
          <p
            role="alert"
            className="m-0 rounded-xl border border-red-400/25 bg-[var(--naro-danger-soft)] px-3.5 py-2.5 text-xs text-red-200"
          >
            {errorMsg}
          </p>
        ) : null}

        <div className="flex items-center justify-end gap-2.5 border-t border-white/[0.08] pt-4">
          <Button variant="ghost" size="md" disabled={saving || uploading} onClick={() => onOpenChange(false)}>
            取消
          </Button>
          <Button type="submit" variant="primary" size="md" loading={saving} disabled={uploading}>
            保存资料
          </Button>
        </div>
      </form>
    </AdaptiveSheet>
  )
}
