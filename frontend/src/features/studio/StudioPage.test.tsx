import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { StudioPage } from '@/features/studio/StudioPage'
import * as characterApi from '@/services/characterApi'
import * as uploadApi from '@/services/uploadApi'
import { useAuthStore } from '@/stores/authStore'
import type { ApiSchema } from '@/types/api'

vi.mock('@/services/characterApi', async () => {
  const actual = await vi.importActual<typeof import('@/services/characterApi')>('@/services/characterApi')
  return {
    ...actual,
    createCharacter: vi.fn(),
    updateCharacter: vi.fn(),
    updateCharacterStatus: vi.fn(),
    fetchCharacterDetail: vi.fn(),
    fetchCharacters: vi.fn(),
    deleteCharacter: vi.fn(),
    importCharacterCardFile: vi.fn(),
    exportCharacterCardFile: vi.fn(),
    previewCharacterPrologue: vi.fn(),
  }
})

vi.mock('@/services/uploadApi', async () => {
  const actual = await vi.importActual<typeof import('@/services/uploadApi')>('@/services/uploadApi')
  return {
    ...actual,
    uploadImageFile: vi.fn(),
  }
})

const MOCK_USER: ApiSchema<'UserProfileData'> = {
  user_id: '11111111-1111-4111-8111-111111111111',
  email: 'creator@spikeai.test',
  username: '织梦人',
  avatar_url: '',
  bio: '',
  badges: [],
  creator_level: 2,
  creator_xp: 120,
  player_level: 3,
  player_xp: 340,
  vip_level: 0,
  star_coins: 500,
  moon_gems: 20,
  is_custom_username: true,
  invite_code: 'NARO2026',
  created_at: '2026-01-01T00:00:00Z',
}

function buildCharacterDetail(
  overrides: Partial<ApiSchema<'CharacterDetailData'>> = {},
): ApiSchema<'CharacterDetailData'> {
  return {
    id: '22222222-2222-4222-8222-222222222222',
    creator_id: MOCK_USER.user_id,
    name: '星海执灯人·林栖',
    tagline: '在永夜灯塔守望最后一班航船',
    category: 'fantasy',
    avatar_url: '/api/v1/upload/files/cards/cover.png',
    banner_url: '',
    description: '守塔百年的旅人。',
    personality: '沉静克制',
    scenario: '雾气弥漫的星海港口',
    first_message: '你终于推开了灯塔的铁门。',
    alternate_greetings: ['潮水涨起来之前，先喝杯热茶吧。'],
    example_dialogues: '',
    system_prompt: '',
    post_history_instructions: '',
    creator_notes: '',
    prologue_html: '<section><h2>星海执灯人·林栖</h2><p>永夜守望者</p></section>',
    tags: ['奇幻', '慢热'],
    extensions: {},
    character_version: '1.0.0',
    spec_version: 'v3',
    is_nsfw: false,
    status: 'draft',
    review_note: '',
    source_card_sha256: '',
    published_at: null,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-02T00:00:00Z',
    creator: {
      user_id: MOCK_USER.user_id,
      username: MOCK_USER.username,
      avatar_url: '',
      creator_level: 2,
      follower_count: 18,
    },
    metrics: {
      view_count: 12,
      chat_count: 4,
      message_count: 30,
      like_count: 6,
      favorite_count: 3,
      comment_count: 1,
      rating_count: 2,
      rating_sum: 10,
      average_rating: 5,
      tip_total_coins: 0,
      hot_score: 42,
    },
    is_liked: false,
    is_favorited: false,
    rating: null,
    is_following_creator: false,
    world_book_id: '33333333-3333-4333-8333-333333333333',
    world_book_entry_count: 5,
    ...overrides,
  }
}

function renderStudio(initialPath = '/studio') {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialPath]}>
        <Routes>
          <Route path="/studio" element={<StudioPage />} />
          <Route path="/studio/:characterId" element={<StudioPage />} />
          <Route path="/characters/:characterId" element={<div>角色详情视图</div>} />
          <Route path="/" element={<div>发现广场视图</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('StudioPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useAuthStore.setState({
      accessToken: 'mock-token',
      refreshToken: 'mock-refresh',
      user: MOCK_USER,
      hydrated: true,
      authModalOpen: false,
      authModalMode: 'login',
    })
  })

  afterEach(() => {
    cleanup()
  })

  it('未登录时展示登录引导按钮并可唤起登录弹窗', () => {
    useAuthStore.setState({
      accessToken: null,
      refreshToken: null,
      user: null,
      hydrated: true,
      authModalOpen: false,
    })

    renderStudio('/studio')

    expect(screen.getByText('登录以进入角色创作工坊')).toBeTruthy()
    const loginButton = screen.getByRole('button', { name: /立即登录/ })
    fireEvent.click(loginButton)
    expect(useAuthStore.getState().authModalOpen).toBe(true)
  })

  it('实时预览同步展示角色名称与简介，点击保存草稿正确调用 createCharacter', async () => {
    const createdDetail = buildCharacterDetail({
      id: '44444444-4444-4444-8444-444444444444',
      name: '雾港钟表师·沈砚',
      tagline: '他修补停摆的怀表，也修补错位的记忆',
      description: '隐居在雾港巷尾的钟表师。',
      status: 'draft',
    })
    vi.mocked(characterApi.createCharacter).mockResolvedValue(createdDetail)
    vi.mocked(characterApi.fetchCharacterDetail).mockResolvedValue(createdDetail)

    renderStudio('/studio')

    fireEvent.change(screen.getByLabelText(/角色名称/), {
      target: { value: '雾港钟表师·沈砚' },
    })
    fireEvent.change(screen.getByLabelText(/一句话简介/), {
      target: { value: '他修补停摆的怀表，也修补错位的记忆' },
    })
    fireEvent.change(screen.getByLabelText(/人设描述/), {
      target: { value: '隐居在雾港巷尾的钟表师。' },
    })

    const previewCard = screen.getByLabelText('角色海报实时预览')
    expect(previewCard.textContent).toContain('雾港钟表师·沈砚')
    expect(previewCard.textContent).toContain('他修补停摆的怀表，也修补错位的记忆')

    fireEvent.click(screen.getByRole('button', { name: /保存草稿/ }))

    await waitFor(() => {
      expect(characterApi.createCharacter).toHaveBeenCalledTimes(1)
    })

    expect(vi.mocked(characterApi.createCharacter).mock.calls[0]?.[0]).toMatchObject({
      name: '雾港钟表师·沈砚',
      tagline: '他修补停摆的怀表，也修补错位的记忆',
      description: '隐居在雾港巷尾的钟表师。',
      status: 'draft',
      category: 'fantasy',
      spec_version: 'v3',
    })
  })

  it('上传 .png 角色卡文件调用 importCharacterCardFile 并展示世界书导入反馈', async () => {
    const importedDetail = buildCharacterDetail({
      id: '55555555-5555-4555-8555-555555555555',
      name: '白银炼金术士·艾琳',
    })
    vi.mocked(characterApi.importCharacterCardFile).mockResolvedValue({
      character: importedDetail,
      imported_world_book_id: '66666666-6666-4666-8666-666666666666',
      imported_world_book_entries: 7,
      spec_version: 'v3',
    })

    renderStudio('/studio')

    fireEvent.click(screen.getByRole('button', { name: /导入 ST 角色卡/ }))

    const fileInput = screen.getByLabelText('选择 SillyTavern 角色卡文件')
    const pngFile = new File([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], 'irene_v3.png', {
      type: 'image/png',
    })
    fireEvent.change(fileInput, { target: { files: [pngFile] } })

    await waitFor(() => {
      expect(characterApi.importCharacterCardFile).toHaveBeenCalledTimes(1)
    })

    expect(vi.mocked(characterApi.importCharacterCardFile).mock.calls[0]?.[0]).toBe(pngFile)
    expect(vi.mocked(characterApi.importCharacterCardFile).mock.calls[0]?.[1]).toEqual({
      category: 'fantasy',
      status: 'draft',
      isNsfw: false,
    })

    expect(await screen.findByText(/导入成功：白银炼金术士·艾琳/)).toBeTruthy()
    expect(screen.getByText(/已同步导入内嵌单轨世界书/)).toBeTruthy()
    expect(screen.getByText('7')).toBeTruthy()
  })

  it('支持通过流式代理上传封面图并调用序言接口生成安全序言', async () => {
    vi.mocked(uploadApi.uploadImageFile).mockResolvedValue({
      url: '/api/v1/upload/files/cards/demo.png',
      object_key: 'cards/demo.png',
      folder: 'cards',
      content_type: 'image/png',
      size_bytes: 2048,
      sha256: 'abc123',
    })
    vi.mocked(characterApi.previewCharacterPrologue).mockResolvedValue({
      prologue_html: '<section><h2>林栖</h2><p>灯火未熄</p></section>',
      theme: 'obsidian_amber',
      plain_summary: '林栖 | 灯火未熄',
    })

    renderStudio('/studio')

    fireEvent.change(screen.getByLabelText(/角色名称/), { target: { value: '林栖' } })

    const avatarFile = new File([new Uint8Array([1, 2, 3])], 'cover.png', { type: 'image/png' })
    fireEvent.change(screen.getByLabelText('上传 3:4 封面图'), {
      target: { files: [avatarFile] },
    })

    await waitFor(() => {
      expect(uploadApi.uploadImageFile).toHaveBeenCalledWith(avatarFile, 'cards')
    })

    fireEvent.click(screen.getByRole('button', { name: /生成安全序言/ }))
    await waitFor(() => {
      expect(characterApi.previewCharacterPrologue).toHaveBeenCalledTimes(1)
    })

    fireEvent.click(screen.getByRole('button', { name: /安全序言预览/ }))
    expect(await screen.findByText('灯火未熄')).toBeTruthy()
  })

  it('编辑非本人角色卡时展示无权编辑引导并拦截表单渲染', async () => {
    const foreignDetail = buildCharacterDetail({
      id: '77777777-7777-4777-8777-777777777777',
      creator_id: '99999999-9999-4999-8999-999999999999',
      name: '他人作品',
    })
    vi.mocked(characterApi.fetchCharacterDetail).mockResolvedValue(foreignDetail)

    renderStudio(`/studio/${foreignDetail.id}`)

    expect(await screen.findByText('无权编辑他人创作的角色卡')).toBeTruthy()
    expect(screen.queryByLabelText(/角色名称/)).toBeNull()
  })

  it('本人编辑态回填角色卡并发布时依次调用 updateCharacter 与 updateCharacterStatus', async () => {
    const draftDetail = buildCharacterDetail({
      id: '88888888-8888-4888-8888-888888888888',
      status: 'draft',
    })
    const publishedDetail = buildCharacterDetail({
      id: draftDetail.id,
      status: 'published',
      updated_at: '2026-01-03T00:00:00Z',
    })
    vi.mocked(characterApi.fetchCharacterDetail).mockResolvedValue(draftDetail)
    vi.mocked(characterApi.updateCharacter).mockResolvedValue(draftDetail)
    vi.mocked(characterApi.updateCharacterStatus).mockResolvedValue(publishedDetail)

    renderStudio(`/studio/${draftDetail.id}`)

    const nameInput = (await screen.findByLabelText(/角色名称/)) as HTMLInputElement
    await waitFor(() => {
      expect(nameInput.value).toBe('星海执灯人·林栖')
    })

    fireEvent.click(screen.getByRole('button', { name: /发布角色/ }))

    await waitFor(() => {
      expect(characterApi.updateCharacter).toHaveBeenCalledTimes(1)
      expect(characterApi.updateCharacterStatus).toHaveBeenCalledWith(draftDetail.id, {
        status: 'published',
      })
    })
  })
})
