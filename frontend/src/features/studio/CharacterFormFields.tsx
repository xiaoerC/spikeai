import { ImagePlus, ShieldAlert, Tag, UserRound, X } from 'lucide-react'
import { type ChangeEvent, type KeyboardEvent, useRef, useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge, SurfaceCard } from '@/components/primitives/Card'
import { FieldLabel, Input, Select } from '@/components/primitives/Input'
import { CharacterPromptSection } from '@/features/studio/CharacterPromptSection'
import {
  MAX_STUDIO_TAGS,
  MAX_TAG_LENGTH,
  SPEC_VERSION_OPTIONS,
  type SpecVersion,
  STUDIO_CATEGORIES,
  type StudioFormState,
} from '@/features/studio/studioConstants'
import { extractErrorMessage } from '@/services/http'
import { type UploadImageFolder, uploadImageFile } from '@/services/uploadApi'

export interface CharacterFormFieldsProps {
  form: StudioFormState
  onChange: <K extends keyof StudioFormState>(field: K, value: StudioFormState[K]) => void
  disabled?: boolean
  nameError?: string
}

interface MediaUploadSlotProps {
  id: string
  label: string
  hint: string
  inputAriaLabel: string
  buttonLabel: string
  buttonVariant: 'amber' | 'ghost'
  placeholder: string
  value: string
  folder: UploadImageFolder
  successMessage: string
  disabled: boolean
  onChange: (nextUrl: string) => void
}

function MediaUploadSlot({
  id,
  label,
  hint,
  inputAriaLabel,
  buttonLabel,
  buttonVariant,
  placeholder,
  value,
  folder,
  successMessage,
  disabled,
  onChange,
}: MediaUploadSlotProps) {
  const fileRef = useRef<HTMLInputElement | null>(null)
  const [uploading, setUploading] = useState(false)

  const handleFileChange = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setUploading(true)
    try {
      const uploaded = await uploadImageFile(file, folder)
      onChange(uploaded.url)
      toast.success(successMessage)
    } catch (err) {
      toast.error(extractErrorMessage(err, '图片上传失败，请确认为 PNG/JPEG/WEBP 格式'))
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="flex flex-col gap-2 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3.5">
      <FieldLabel htmlFor={id} hint={hint}>
        {label}
      </FieldLabel>
      <input
        ref={fileRef}
        type="file"
        aria-label={inputAriaLabel}
        accept="image/png,image/jpeg,image/webp"
        className="sr-only"
        disabled={disabled || uploading}
        onChange={(e) => {
          void handleFileChange(e)
        }}
      />
      <div className="flex items-center gap-2">
        <Button
          variant={buttonVariant}
          size="sm"
          loading={uploading}
          disabled={disabled}
          onClick={() => fileRef.current?.click()}
        >
          <ImagePlus className="h-3.5 w-3.5" aria-hidden="true" />
          {buttonLabel}
        </Button>
        {value ? (
          <Button variant="subtle" size="sm" disabled={disabled} onClick={() => onChange('')}>
            清空
          </Button>
        ) : null}
      </div>
      <Input
        id={id}
        value={value}
        maxLength={1024}
        disabled={disabled}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  )
}

/**
 * 角色创作工坊结构化人设表单。
 * 承载基础档案、标签管理与后端流式代理封面/横幅上传，并组合叙事设定与安全序言分区。
 */
export function CharacterFormFields({ form, onChange, disabled = false, nameError }: CharacterFormFieldsProps) {
  const [tagDraft, setTagDraft] = useState('')

  const hasCustomCategory =
    Boolean(form.category) && !STUDIO_CATEGORIES.some((option) => option.value === form.category)

  const handleAddTag = () => {
    const cleaned = tagDraft.trim().slice(0, MAX_TAG_LENGTH)
    if (!cleaned) return
    if (form.tags.length >= MAX_STUDIO_TAGS) {
      toast.error(`最多添加 ${MAX_STUDIO_TAGS} 枚角色标签`)
      return
    }
    if (!form.tags.includes(cleaned)) {
      onChange('tags', [...form.tags, cleaned])
    }
    setTagDraft('')
  }

  const handleTagKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Enter') {
      event.preventDefault()
      handleAddTag()
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <SurfaceCard className="flex flex-col gap-4">
        <div className="flex items-center gap-2">
          <UserRound className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
          <h2 className="m-0 text-sm font-semibold text-[var(--naro-text)]">基础档案与标签</h2>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="studio-name" required hint="最多 120 字">
              角色名称
            </FieldLabel>
            <Input
              id="studio-name"
              value={form.name}
              maxLength={120}
              disabled={disabled}
              hasError={Boolean(nameError)}
              placeholder="例如：星海执灯人·林栖"
              onChange={(e) => onChange('name', e.target.value)}
            />
            {nameError ? (
              <span role="alert" className="text-xs text-[var(--naro-danger)]">
                {nameError}
              </span>
            ) : null}
          </div>

          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="studio-tagline" hint="海报副标题，最多 280 字">
              一句话简介
            </FieldLabel>
            <Input
              id="studio-tagline"
              value={form.tagline}
              maxLength={280}
              disabled={disabled}
              placeholder="用一句话点亮角色的宿命张力与冲突"
              onChange={(e) => onChange('tagline', e.target.value)}
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="studio-category">题材分类</FieldLabel>
            <Select
              id="studio-category"
              value={form.category}
              disabled={disabled}
              onChange={(e) => onChange('category', e.target.value)}
            >
              {STUDIO_CATEGORIES.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
              {hasCustomCategory ? <option value={form.category}>{form.category}</option> : null}
            </Select>
          </div>

          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="studio-spec-version">规格版本</FieldLabel>
            <Select
              id="studio-spec-version"
              value={form.spec_version}
              disabled={disabled}
              onChange={(e) => onChange('spec_version', e.target.value as SpecVersion)}
            >
              {SPEC_VERSION_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </div>

          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="studio-char-version" hint="语义版本号">
              角色卡版本
            </FieldLabel>
            <Input
              id="studio-char-version"
              value={form.character_version}
              maxLength={32}
              disabled={disabled}
              placeholder="1.0.0"
              onChange={(e) => onChange('character_version', e.target.value)}
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/[0.08] bg-white/[0.02] px-3.5 py-2.5">
          <div className="flex items-center gap-2.5">
            <ShieldAlert className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
            <div className="flex flex-col">
              <span className="text-xs font-medium text-[var(--naro-text)]">成人内容分级（NSFW）</span>
              <span className="text-[11px] text-[var(--naro-text-muted)]">
                开启后海报将标记 18+ 徽标并遵守对应内容展示规范。
              </span>
            </div>
          </div>
          <Button
            variant={form.is_nsfw ? 'danger' : 'ghost'}
            size="sm"
            role="switch"
            aria-checked={form.is_nsfw}
            disabled={disabled}
            onClick={() => onChange('is_nsfw', !form.is_nsfw)}
          >
            {form.is_nsfw ? '已开启 18+' : '未开启'}
          </Button>
        </div>

        <div className="flex flex-col gap-2">
          <FieldLabel htmlFor="studio-tag-input" hint={`${form.tags.length} / ${MAX_STUDIO_TAGS} 枚，回车或点击添加`}>
            角色标签
          </FieldLabel>
          <div className="flex items-center gap-2">
            <Input
              id="studio-tag-input"
              value={tagDraft}
              maxLength={MAX_TAG_LENGTH}
              disabled={disabled || form.tags.length >= MAX_STUDIO_TAGS}
              placeholder="输入标签，例如：克苏鲁、慢热、双强"
              onChange={(e) => setTagDraft(e.target.value)}
              onKeyDown={handleTagKeyDown}
            />
            <Button
              variant="ghost"
              size="md"
              disabled={disabled || !tagDraft.trim() || form.tags.length >= MAX_STUDIO_TAGS}
              onClick={handleAddTag}
            >
              <Tag className="h-3.5 w-3.5" aria-hidden="true" />
              添加
            </Button>
          </div>
          {form.tags.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
              {form.tags.map((tag) => (
                <Badge key={tag} tone="amber" className="pr-1">
                  <span>#{tag}</span>
                  <Button
                    variant="subtle"
                    size="icon"
                    aria-label={`移除标签 ${tag}`}
                    disabled={disabled}
                    className="h-4 w-4 rounded-full p-0 text-amber-200 hover:bg-amber-400/20"
                    onClick={() =>
                      onChange(
                        'tags',
                        form.tags.filter((item) => item !== tag),
                      )
                    }
                  >
                    <X className="h-3 w-3" aria-hidden="true" />
                  </Button>
                </Badge>
              ))}
            </div>
          ) : null}
        </div>
      </SurfaceCard>

      <SurfaceCard className="flex flex-col gap-4">
        <div className="flex items-center gap-2">
          <ImagePlus className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
          <h2 className="m-0 text-sm font-semibold text-[var(--naro-text)]">视觉资产（流式安全代理上传）</h2>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <MediaUploadSlot
            id="studio-avatar-url"
            label="3:4 海报封面图"
            hint="推荐 3:4 竖版 PNG/JPEG/WEBP"
            inputAriaLabel="上传 3:4 封面图"
            buttonLabel="上传封面"
            buttonVariant="amber"
            placeholder="/api/v1/upload/files/cards/... 或 https://..."
            value={form.avatar_url}
            folder="cards"
            successMessage="3:4 海报封面上传成功"
            disabled={disabled}
            onChange={(url) => onChange('avatar_url', url)}
          />
          <MediaUploadSlot
            id="studio-banner-url"
            label="详情页横幅图"
            hint="推荐 16:6 横幅"
            inputAriaLabel="上传详情页横幅图"
            buttonLabel="上传横幅"
            buttonVariant="ghost"
            placeholder="/api/v1/upload/files/banners/... 或 https://..."
            value={form.banner_url}
            folder="banners"
            successMessage="详情横幅图上传成功"
            disabled={disabled}
            onChange={(url) => onChange('banner_url', url)}
          />
        </div>
      </SurfaceCard>

      <CharacterPromptSection form={form} onChange={onChange} disabled={disabled} />
    </div>
  )
}
