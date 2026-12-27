import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  BookOpen,
  CheckCircle2,
  ExternalLink,
  FileUp,
  PencilLine,
  ShieldAlert,
  Sparkles,
  Upload,
  X,
} from 'lucide-react'
import { type ChangeEvent, type DragEvent, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge, SurfaceCard } from '@/components/primitives/Card'
import { FieldLabel, Select } from '@/components/primitives/Input'
import {
  type CreatorEditableStatus,
  getCategoryLabel,
  IMPORT_STATUS_OPTIONS,
  STUDIO_CATEGORIES,
} from '@/features/studio/studioConstants'
import { importCharacterCardFile } from '@/services/characterApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'

export interface CardImportPanelProps {
  onImportSuccess?: (result: ApiSchema<'CharacterImportData'>) => void
  onClose?: () => void
}

function isSupportedCardFile(file: File): boolean {
  const lower = file.name.toLowerCase()
  return (
    lower.endsWith('.png') || lower.endsWith('.json') || file.type === 'image/png' || file.type === 'application/json'
  )
}

/**
 * SillyTavern V2/V3 PNG 与 JSON 角色卡导入面板。
 * 支持拖拽与点击选文件，自动经后端解析封面、人设与内嵌单轨世界书并返回可追溯摘要。
 */
export function CardImportPanel({ onImportSuccess, onClose }: CardImportPanelProps) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const fileInputRef = useRef<HTMLInputElement | null>(null)

  const [category, setCategory] = useState('fantasy')
  const [status, setStatus] = useState<CreatorEditableStatus>('draft')
  const [isNsfw, setIsNsfw] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [selectedFileName, setSelectedFileName] = useState('')
  const [errorMsg, setErrorMsg] = useState('')
  const [importResult, setImportResult] = useState<ApiSchema<'CharacterImportData'> | null>(null)

  const importMutation = useMutation({
    mutationFn: (file: File) =>
      importCharacterCardFile(file, {
        category,
        status,
        isNsfw,
      }),
    onSuccess: (data) => {
      setErrorMsg('')
      setImportResult(data)
      void queryClient.invalidateQueries({ queryKey: queryKeys.myCharacters() })
      void queryClient.invalidateQueries({ queryKey: queryKeys.characters() })
      const wbHint = data.imported_world_book_id
        ? `，已同步导入 ${data.imported_world_book_entries ?? 0} 条世界书词条`
        : ''
      toast.success(`已导入「${data.character.name}」${wbHint}`)
      onImportSuccess?.(data)
    },
    onError: (err) => {
      const message = extractErrorMessage(err, '角色卡解析或导入失败，请核对文件格式')
      setErrorMsg(message)
      toast.error(message)
    },
  })

  const handleDispatchFile = (file: File | undefined) => {
    if (!file) return
    if (!isSupportedCardFile(file)) {
      const msg = '仅支持导入 SillyTavern 规范的 .png 或 .json 角色卡文件'
      setErrorMsg(msg)
      toast.error(msg)
      return
    }
    setErrorMsg('')
    setSelectedFileName(file.name)
    importMutation.mutate(file)
  }

  const handleFileInputChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    handleDispatchFile(file)
  }

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    if (!dragging) setDragging(true)
  }

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    setDragging(false)
  }

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    setDragging(false)
    handleDispatchFile(event.dataTransfer.files?.[0])
  }

  const handleReset = () => {
    setImportResult(null)
    setSelectedFileName('')
    setErrorMsg('')
  }

  return (
    <SurfaceCard className="flex flex-col gap-4 border-amber-400/25 bg-[var(--naro-surface)]">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2.5">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-amber-400/30 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]">
            <FileUp className="h-4 w-4" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <h2 className="m-0 text-sm font-semibold text-[var(--naro-text)]">导入 SillyTavern V2 / V3 角色卡</h2>
            <p className="m-0 text-xs text-[var(--naro-text-muted)]">
              支持隐写元数据 PNG 与原始 JSON，自动提取封面并将内嵌世界书落入单轨世界书表。
            </p>
          </div>
        </div>
        {onClose ? (
          <Button variant="subtle" size="icon" aria-label="收起导入面板" onClick={onClose}>
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        ) : null}
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="flex flex-col gap-1.5">
          <FieldLabel htmlFor="studio-import-category">导入题材分类</FieldLabel>
          <Select
            id="studio-import-category"
            value={category}
            disabled={importMutation.isPending}
            onChange={(e) => setCategory(e.target.value)}
          >
            {STUDIO_CATEGORIES.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </Select>
        </div>

        <div className="flex flex-col gap-1.5">
          <FieldLabel htmlFor="studio-import-status">初始发布状态</FieldLabel>
          <Select
            id="studio-import-status"
            value={status}
            disabled={importMutation.isPending}
            onChange={(e) => setStatus(e.target.value as CreatorEditableStatus)}
          >
            {IMPORT_STATUS_OPTIONS.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </Select>
        </div>

        <div className="flex flex-col gap-1.5">
          <FieldLabel>内容分级</FieldLabel>
          <Button
            variant={isNsfw ? 'danger' : 'ghost'}
            size="md"
            role="switch"
            aria-checked={isNsfw}
            disabled={importMutation.isPending}
            className="h-10 w-full justify-between px-3.5"
            onClick={() => setIsNsfw((prev) => !prev)}
          >
            <span className="inline-flex items-center gap-1.5 text-xs">
              <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
              {isNsfw ? '成人分级 (18+)' : '常规分级'}
            </span>
            <span className="text-[11px] opacity-80">{isNsfw ? '已开启' : '未开启'}</span>
          </Button>
        </div>
      </div>

      <div
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className={cn(
          'flex flex-col items-center justify-center gap-3 rounded-2xl border border-dashed px-5 py-7 text-center transition-colors',
          dragging
            ? 'border-amber-400/70 bg-[var(--naro-amber-soft)]'
            : 'border-white/[0.14] bg-white/[0.02] hover:border-white/[0.22]',
        )}
      >
        <input
          ref={fileInputRef}
          type="file"
          aria-label="选择 SillyTavern 角色卡文件"
          accept=".png,.json,image/png,application/json"
          className="sr-only"
          disabled={importMutation.isPending}
          onChange={handleFileInputChange}
        />

        <div className="flex h-11 w-11 items-center justify-center rounded-2xl border border-white/[0.1] bg-white/[0.04] text-[var(--naro-amber-bright)]">
          <Upload className="h-5 w-5" aria-hidden="true" />
        </div>

        <div className="flex flex-col gap-1">
          <p className="m-0 text-sm font-medium text-[var(--naro-text)]">
            {importMutation.isPending
              ? `正在解析并安全持久化「${selectedFileName}」…`
              : '拖拽 .png / .json 角色卡到此处，或点击下方按钮选择文件'}
          </p>
          <p className="m-0 text-xs text-[var(--naro-text-muted)]">
            经后端流式魔数校验与防炸弹扫描，优先读取 ccv3 元数据并向后兼容 chara V2。
          </p>
        </div>

        <Button
          variant="amber"
          size="md"
          loading={importMutation.isPending}
          onClick={() => fileInputRef.current?.click()}
        >
          <FileUp className="h-4 w-4" aria-hidden="true" />
          选择角色卡文件
        </Button>
      </div>

      {errorMsg ? (
        <p
          role="alert"
          className="m-0 rounded-xl border border-red-400/25 bg-[var(--naro-danger-soft)] px-3.5 py-2.5 text-xs text-red-200"
        >
          {errorMsg}
        </p>
      ) : null}

      {importResult ? (
        <div
          aria-live="polite"
          className="flex flex-col gap-3 rounded-2xl border border-emerald-400/25 bg-[var(--naro-success-soft)] p-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold text-emerald-200">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-[var(--naro-success)]" aria-hidden="true" />
              <span>导入成功：{importResult.character.name}</span>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge tone="amber">{importResult.spec_version.toUpperCase()} 规范</Badge>
              <Badge tone="neutral">{getCategoryLabel(importResult.character.category)}</Badge>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--naro-text-secondary)]">
            <BookOpen className="h-3.5 w-3.5 shrink-0 text-[var(--naro-amber-bright)]" aria-hidden="true" />
            {importResult.imported_world_book_id ? (
              <span>
                已同步导入内嵌单轨世界书，共{' '}
                <strong className="tabular-nums text-[var(--naro-text)]">
                  {importResult.imported_world_book_entries ?? 0}
                </strong>{' '}
                条词条
              </span>
            ) : (
              <span>该角色卡未包含内嵌世界书（可后续在对话工坊挂载独立世界书）</span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-1">
            <Button
              variant="primary"
              size="sm"
              onClick={() => {
                navigate(`/studio/${importResult.character.id}`)
              }}
            >
              <PencilLine className="h-3.5 w-3.5" aria-hidden="true" />
              进入编辑态
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                navigate(`/characters/${importResult.character.id}`)
              }}
            >
              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
              查看角色详情
            </Button>
            <Button variant="subtle" size="sm" onClick={handleReset}>
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              继续导入
            </Button>
          </div>
        </div>
      ) : null}
    </SurfaceCard>
  )
}
