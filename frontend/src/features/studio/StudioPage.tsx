import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  AlertTriangle,
  Compass,
  ExternalLink,
  FileUp,
  FolderKanban,
  Lock,
  LogIn,
  PlusCircle,
  Save,
  Send,
  Sparkles,
} from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton, SurfaceCard } from '@/components/primitives/Card'
import { CardImportPanel } from '@/features/studio/CardImportPanel'
import { CharacterFormFields } from '@/features/studio/CharacterFormFields'
import { MyCharactersDrawer } from '@/features/studio/MyCharactersDrawer'
import { StudioPreviewPanel } from '@/features/studio/StudioPreviewPanel'
import {
  CHARACTER_STATUS_META,
  createDefaultStudioForm,
  detailToStudioForm,
  formToCreateRequest,
  formToUpdateRequest,
  type StudioFormState,
  validateStudioForm,
} from '@/features/studio/studioConstants'
import { createCharacter, fetchCharacterDetail, updateCharacter, updateCharacterStatus } from '@/services/characterApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { useAuthStore } from '@/stores/authStore'
import type { ApiSchema } from '@/types/api'

type SubmitIntent = 'draft' | 'publish'

/**
 * 叙梦 Naro C 端角色创作工坊与 SillyTavern V2/V3 导入主页面。
 * 支持新建模式（`/studio`）与编辑模式（`/studio/:characterId`），采用桌面 12 栏实时预览工作台布局。
 */
export function StudioPage() {
  const { characterId } = useParams<{ characterId?: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const user = useAuthStore((s) => s.user)
  const openAuthModal = useAuthStore((s) => s.openAuthModal)

  const isAuthenticated = Boolean(user)
  const isEditMode = Boolean(characterId)

  const [form, setForm] = useState<StudioFormState>(() => createDefaultStudioForm())
  const [hydratedKey, setHydratedKey] = useState<string>('')
  const [nameError, setNameError] = useState<string>('')
  const [showImportPanel, setShowImportPanel] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [pendingIntent, setPendingIntent] = useState<SubmitIntent | null>(null)

  const detailQuery = useQuery({
    queryKey: characterId ? queryKeys.character(characterId) : (['characters', 'studio-new'] as const),
    queryFn: ({ signal }) => fetchCharacterDetail(characterId ?? '', signal),
    enabled: isEditMode && isAuthenticated,
  })

  useEffect(() => {
    if (!characterId) {
      if (hydratedKey !== 'new') {
        setForm(createDefaultStudioForm())
        setHydratedKey('new')
        setNameError('')
      }
      return
    }
    const detail = detailQuery.data
    if (!detail) return
    const nextKey = `${detail.id}:${detail.updated_at}`
    if (nextKey !== hydratedKey) {
      setForm(detailToStudioForm(detail))
      setHydratedKey(nextKey)
      setNameError('')
    }
  }, [characterId, detailQuery.data, hydratedKey])

  const handleFieldChange = useCallback(
    <K extends keyof StudioFormState>(field: K, value: StudioFormState[K]) => {
      if (field === 'name' && nameError) {
        setNameError('')
      }
      setForm((prev) => ({ ...prev, [field]: value }))
    },
    [nameError],
  )

  const syncAfterSave = useCallback(
    (saved: ApiSchema<'CharacterDetailData'>) => {
      queryClient.setQueryData(queryKeys.character(saved.id), saved)
      void queryClient.invalidateQueries({ queryKey: queryKeys.myCharacters() })
      void queryClient.invalidateQueries({ queryKey: queryKeys.characters() })
      setHydratedKey(`${saved.id}:${saved.updated_at}`)
    },
    [queryClient],
  )

  const submitMutation = useMutation({
    mutationFn: async (intent: SubmitIntent): Promise<ApiSchema<'CharacterDetailData'>> => {
      if (!isEditMode || !characterId) {
        const targetStatus = intent === 'publish' ? 'published' : 'draft'
        return createCharacter(formToCreateRequest(form, targetStatus))
      }

      const updated = await updateCharacter(characterId, formToUpdateRequest(form))
      const currentStatus = detailQuery.data?.status ?? updated.status
      if (currentStatus === 'banned') {
        return updated
      }
      if (intent === 'publish' && updated.status !== 'published') {
        return updateCharacterStatus(characterId, { status: 'published' })
      }
      if (intent === 'draft' && updated.status !== 'draft') {
        return updateCharacterStatus(characterId, { status: 'draft' })
      }
      return updated
    },
    onMutate: (intent) => {
      setPendingIntent(intent)
    },
    onSuccess: (saved, intent) => {
      syncAfterSave(saved)
      if (intent === 'publish') {
        toast.success(`「${saved.name}」已公开发布至角色广场`)
      } else if (isEditMode && saved.status === 'banned') {
        toast.success(`「${saved.name}」设定修订已保存`)
      } else {
        toast.success(`「${saved.name}」草稿已保存`)
      }
      if (!isEditMode) {
        navigate(`/studio/${saved.id}`, { replace: true })
      }
    },
    onError: (err) => {
      toast.error(extractErrorMessage(err, '保存角色卡失败，请核对填写内容'))
    },
    onSettled: () => {
      setPendingIntent(null)
    },
  })

  const handleSubmit = (intent: SubmitIntent) => {
    const validationError = validateStudioForm(form)
    if (validationError) {
      if (!form.name.trim()) {
        setNameError(validationError)
      }
      toast.error(validationError)
      return
    }
    submitMutation.mutate(intent)
  }

  if (!isAuthenticated) {
    return (
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-6 py-4">
        <SurfaceCard className="p-6 md:p-10">
          <EmptyState
            icon={<Sparkles className="h-5 w-5" aria-hidden="true" />}
            title="登录以进入角色创作工坊"
            description="登录后即可创建与发布原创角色卡、上传 3:4 电影海报封面、导入 SillyTavern V2/V3 角色卡及单轨世界书，并集中管理你的全部作品。"
            action={
              <>
                <Button variant="primary" size="lg" onClick={() => openAuthModal('login')}>
                  <LogIn className="h-4 w-4" aria-hidden="true" />
                  立即登录 / 注册
                </Button>
                <Button variant="ghost" size="lg" onClick={() => navigate('/')}>
                  <Compass className="h-4 w-4" aria-hidden="true" />
                  先逛逛角色广场
                </Button>
              </>
            }
          />
        </SurfaceCard>
      </div>
    )
  }

  if (isEditMode && detailQuery.isPending) {
    return (
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
        <Skeleton className="h-20 w-full rounded-2xl" />
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="flex flex-col gap-4 lg:col-span-7">
            <Skeleton className="h-64 w-full rounded-2xl" />
            <Skeleton className="h-80 w-full rounded-2xl" />
          </div>
          <div className="lg:col-span-5">
            <Skeleton className="h-[34rem] w-full rounded-2xl" />
          </div>
        </div>
      </div>
    )
  }

  if (isEditMode && detailQuery.isError) {
    return (
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-6 py-4">
        <SurfaceCard className="p-6 md:p-8">
          <EmptyState
            icon={<AlertTriangle className="h-5 w-5" aria-hidden="true" />}
            title="无法加载该角色卡"
            description={extractErrorMessage(detailQuery.error, '该角色卡可能已被删除或你暂无权限访问')}
            action={
              <>
                <Button
                  variant="ghost"
                  size="md"
                  onClick={() => {
                    void detailQuery.refetch()
                  }}
                >
                  重新加载
                </Button>
                <Button variant="primary" size="md" onClick={() => navigate('/studio')}>
                  <PlusCircle className="h-4 w-4" aria-hidden="true" />
                  新建空白角色卡
                </Button>
              </>
            }
          />
        </SurfaceCard>
      </div>
    )
  }

  const editingDetail = isEditMode ? detailQuery.data : undefined
  const isOwner = !isEditMode || !editingDetail || editingDetail.creator_id === user?.user_id

  if (isEditMode && editingDetail && !isOwner) {
    return (
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-6 py-4">
        <SurfaceCard className="p-6 md:p-8">
          <EmptyState
            icon={<Lock className="h-5 w-5" aria-hidden="true" />}
            title="无权编辑他人创作的角色卡"
            description={`「${editingDetail.name}」由 ${editingDetail.creator.username} 创作，仅创作者本人可在工坊中修改设定与发布状态。`}
            action={
              <>
                <Button variant="primary" size="md" onClick={() => navigate(`/characters/${editingDetail.id}`)}>
                  <ExternalLink className="h-4 w-4" aria-hidden="true" />
                  查看角色详情
                </Button>
                <Button variant="ghost" size="md" onClick={() => navigate('/studio')}>
                  <PlusCircle className="h-4 w-4" aria-hidden="true" />
                  创作我的新角色
                </Button>
              </>
            }
          />
        </SurfaceCard>
      </div>
    )
  }

  const isBanned = editingDetail?.status === 'banned'
  const statusMeta = editingDetail ? CHARACTER_STATUS_META[editingDetail.status] : null
  const draftButtonLabel = isBanned ? '保存修订' : '保存草稿'

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
      <header className="naro-surface-card flex flex-col gap-4 p-4 md:p-5 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex min-w-0 flex-col gap-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="m-0 text-xl font-semibold tracking-tight text-[var(--naro-text)] md:text-2xl">
              {isEditMode ? '编辑角色卡' : '创作新角色'}
            </h1>
            {statusMeta ? <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge> : null}
            {isEditMode ? (
              <Button variant="subtle" size="sm" onClick={() => navigate('/studio')}>
                <PlusCircle className="h-3.5 w-3.5" aria-hidden="true" />
                新建角色
              </Button>
            ) : null}
          </div>
          <p className="m-0 text-xs text-[var(--naro-text-muted)]">
            {isEditMode
              ? `正在编辑「${editingDetail?.name ?? form.name}」，所有修改实时映射至右侧 3:4 海报与开场白预览。`
              : '填写结构化人设或直接导入 SillyTavern V2/V3 角色卡，右侧同步预览成片效果。'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="ghost" size="md" onClick={() => setDrawerOpen(true)}>
            <FolderKanban className="h-4 w-4" aria-hidden="true" />
            我的作品
          </Button>
          <Button
            variant={showImportPanel ? 'amber' : 'ghost'}
            size="md"
            aria-expanded={showImportPanel}
            onClick={() => setShowImportPanel((prev) => !prev)}
          >
            <FileUp className="h-4 w-4" aria-hidden="true" />
            导入 ST 角色卡
          </Button>
          <Button
            variant="ghost"
            size="md"
            loading={pendingIntent === 'draft'}
            disabled={submitMutation.isPending && pendingIntent !== 'draft'}
            onClick={() => handleSubmit('draft')}
          >
            <Save className="h-4 w-4" aria-hidden="true" />
            {draftButtonLabel}
          </Button>
          <Button
            variant="primary"
            size="md"
            loading={pendingIntent === 'publish'}
            disabled={isBanned || (submitMutation.isPending && pendingIntent !== 'publish')}
            title={isBanned ? '该角色已被封禁，暂不可自助公开发布' : undefined}
            onClick={() => handleSubmit('publish')}
          >
            <Send className="h-4 w-4" aria-hidden="true" />
            发布角色
          </Button>
        </div>
      </header>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section aria-label="角色设定编辑区" className="flex min-w-0 flex-col gap-5 lg:col-span-7">
          {showImportPanel ? <CardImportPanel onClose={() => setShowImportPanel(false)} /> : null}
          <CharacterFormFields
            form={form}
            onChange={handleFieldChange}
            disabled={submitMutation.isPending}
            nameError={nameError}
          />
        </section>

        <aside aria-label="实时预览区" className="min-w-0 lg:sticky lg:top-6 lg:col-span-5 lg:self-start">
          <StudioPreviewPanel
            form={form}
            characterId={editingDetail?.id}
            characterStatus={editingDetail?.status}
            reviewNote={editingDetail?.review_note}
            worldBookEntryCount={editingDetail?.world_book_entry_count ?? 0}
          />
        </aside>
      </div>

      <MyCharactersDrawer
        open={drawerOpen}
        onOpenChange={setDrawerOpen}
        activeCharacterId={editingDetail?.id}
        onEditCharacter={(id) => navigate(`/studio/${id}`)}
        onCharacterDeleted={(deletedId) => {
          if (deletedId === characterId) {
            navigate('/studio', { replace: true })
          }
        }}
      />
    </div>
  )
}
