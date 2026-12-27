import type { BadgeTone } from '@/components/primitives/Card'
import type { ApiSchema } from '@/types/api'

export type CharacterStatus = ApiSchema<'CharacterStatus'>
export type CreatorEditableStatus = ApiSchema<'CharacterStatusUpdateRequest'>['status']
export type SpecVersion = ApiSchema<'CharacterDetailData'>['spec_version']
export type PrologueTheme = NonNullable<ApiSchema<'ProloguePreviewRequest'>['theme']>

export interface CategoryOption {
  readonly value: string
  readonly label: string
}

export interface AlternateGreetingItem {
  id: string
  text: string
}

export interface StudioFormState {
  name: string
  tagline: string
  category: string
  spec_version: SpecVersion
  character_version: string
  is_nsfw: boolean
  tags: string[]
  avatar_url: string
  banner_url: string
  description: string
  personality: string
  scenario: string
  first_message: string
  alternate_greetings: AlternateGreetingItem[]
  example_dialogues: string
  system_prompt: string
  post_history_instructions: string
  creator_notes: string
  prologue_html: string
}

export const MAX_STUDIO_TAGS = 10
export const MAX_TAG_LENGTH = 32
export const MAX_ALT_GREETINGS = 20

/** 角色卡题材分类预设列表。 */
export const STUDIO_CATEGORIES: ReadonlyArray<CategoryOption> = [
  { value: 'fantasy', label: '奇幻' },
  { value: 'modern', label: '现代' },
  { value: 'scifi', label: '科幻' },
  { value: 'historical', label: '古风' },
  { value: 'mystery', label: '悬疑' },
  { value: 'anime', label: '二次元' },
  { value: 'drama', label: '剧情' },
]

/** SillyTavern 角色卡兼容规范版本选项。 */
export const SPEC_VERSION_OPTIONS: ReadonlyArray<{ readonly value: SpecVersion; readonly label: string }> = [
  { value: 'v3', label: 'V3 规范（推荐）' },
  { value: 'v2', label: 'V2 规范（经典兼容）' },
]

/** 安全序言 HTML 预览主题选项。 */
export const PROLOGUE_THEME_OPTIONS: ReadonlyArray<{ readonly value: PrologueTheme; readonly label: string }> = [
  { value: 'obsidian_amber', label: '曜石暖金' },
  { value: 'moonlit_velvet', label: '月影天鹅绒' },
  { value: 'crimson_chronicle', label: '绯红编年史' },
]

/** 导入角色卡时的初始发布状态选项。 */
export const IMPORT_STATUS_OPTIONS: ReadonlyArray<{ readonly value: CreatorEditableStatus; readonly label: string }> = [
  { value: 'draft', label: '草稿（推荐导入后校对）' },
  { value: 'private', label: '私密（仅自己可见）' },
  { value: 'published', label: '直接公开发布' },
]

/** 角色卡发布状态展示文案与徽标语义映射。 */
export const CHARACTER_STATUS_META: Record<CharacterStatus, { readonly label: string; readonly tone: BadgeTone }> = {
  draft: { label: '草稿', tone: 'neutral' },
  published: { label: '已发布', tone: 'success' },
  private: { label: '私密', tone: 'amber' },
  banned: { label: '已封禁', tone: 'danger' },
  deleted: { label: '已删除', tone: 'outline' },
}

export type TextFieldKey =
  | 'description'
  | 'personality'
  | 'scenario'
  | 'first_message'
  | 'example_dialogues'
  | 'system_prompt'
  | 'post_history_instructions'
  | 'creator_notes'

export interface NarrativeTextareaSpec {
  readonly id: string
  readonly field: TextFieldKey
  readonly label: string
  readonly hint?: string
  readonly rows: number
  readonly placeholder: string
  readonly halfWidth?: boolean
}

/** 核心叙事与开场白多行文本字段定义。 */
export const CORE_NARRATIVE_FIELDS: ReadonlyArray<NarrativeTextareaSpec> = [
  {
    id: 'studio-description',
    field: 'description',
    label: '人设描述',
    hint: '支持 {{char}} / {{user}} 宏变量',
    rows: 4,
    placeholder: '描绘角色的外貌气质、身世脉络、秘密动机与语言风格…',
  },
  {
    id: 'studio-personality',
    field: 'personality',
    label: '性格摘要',
    rows: 3,
    placeholder: '例如：外冷内热、克制敏锐、对旧誓言近乎偏执',
    halfWidth: true,
  },
  {
    id: 'studio-scenario',
    field: 'scenario',
    label: '场景与世界观',
    rows: 3,
    placeholder: '界定时代背景、当前相遇地点与正在发生的局势…',
    halfWidth: true,
  },
  {
    id: 'studio-first-message',
    field: 'first_message',
    label: '首条开场白',
    hint: '进入新会话时展示的首条消息',
    rows: 4,
    placeholder: '雨声敲在天文台铜穹顶上，他合上星图抬起眼：「你迟到了十七分钟，{{user}}。」',
  },
]

/** 高阶提示词与创作者说明多行文本字段定义。 */
export const ADVANCED_PROMPT_FIELDS: ReadonlyArray<NarrativeTextareaSpec> = [
  {
    id: 'studio-example-dialogues',
    field: 'example_dialogues',
    label: '示例对话',
    hint: 'SillyTavern mes_example',
    rows: 3,
    placeholder: '<START>\n{{user}}: 你还在等谁？\n{{char}}: 等一个忘了约定的人。',
  },
  {
    id: 'studio-system-prompt',
    field: 'system_prompt',
    label: '系统提示词',
    rows: 3,
    placeholder: '角色级系统约束与文风规范（可选）',
    halfWidth: true,
  },
  {
    id: 'studio-post-history',
    field: 'post_history_instructions',
    label: '历史后指令',
    rows: 3,
    placeholder: '紧贴最近对话末尾注入的强引导指令（可选）',
    halfWidth: true,
  },
  {
    id: 'studio-creator-notes',
    field: 'creator_notes',
    label: '创作者说明',
    hint: '展示给读者，不注入模型提示词',
    rows: 2,
    placeholder: '记录游玩建议、推荐预设或世界观补充说明…',
  },
]

let greetingSeq = 0

/** 生成带有稳定本地标识的备用开场白条目，避免列表渲染使用数组索引键。 */
export function createGreetingItem(text = ''): AlternateGreetingItem {
  greetingSeq += 1
  return {
    id: `greeting-${greetingSeq}-${Math.random().toString(36).slice(2, 7)}`,
    text,
  }
}

/** 按分类键值解析中文题材名称，未知分类保留原值展示。 */
export function getCategoryLabel(category: string): string {
  const matched = STUDIO_CATEGORIES.find((item) => item.value === category)
  return matched ? matched.label : category || '未分类'
}

/** 构造新建角色的空白初始表单状态。 */
export function createDefaultStudioForm(): StudioFormState {
  return {
    name: '',
    tagline: '',
    category: 'fantasy',
    spec_version: 'v3',
    character_version: '1.0.0',
    is_nsfw: false,
    tags: [],
    avatar_url: '',
    banner_url: '',
    description: '',
    personality: '',
    scenario: '',
    first_message: '',
    alternate_greetings: [],
    example_dialogues: '',
    system_prompt: '',
    post_history_instructions: '',
    creator_notes: '',
    prologue_html: '',
  }
}

/** 将后端角色详情 DTO 回填为创作工坊受控表单状态。 */
export function detailToStudioForm(detail: ApiSchema<'CharacterDetailData'>): StudioFormState {
  return {
    name: detail.name,
    tagline: detail.tagline ?? '',
    category: detail.category || 'fantasy',
    spec_version: detail.spec_version,
    character_version: detail.character_version ?? '1.0.0',
    is_nsfw: Boolean(detail.is_nsfw),
    tags: [...(detail.tags ?? [])].slice(0, MAX_STUDIO_TAGS),
    avatar_url: detail.avatar_url ?? '',
    banner_url: detail.banner_url ?? '',
    description: detail.description ?? '',
    personality: detail.personality ?? '',
    scenario: detail.scenario ?? '',
    first_message: detail.first_message ?? '',
    alternate_greetings: (detail.alternate_greetings ?? []).map((text) => createGreetingItem(text)),
    example_dialogues: detail.example_dialogues ?? '',
    system_prompt: detail.system_prompt ?? '',
    post_history_instructions: detail.post_history_instructions ?? '',
    creator_notes: detail.creator_notes ?? '',
    prologue_html: detail.prologue_html ?? '',
  }
}

function isAllowedMediaUrl(rawUrl: string): boolean {
  const trimmed = rawUrl.trim()
  if (!trimmed) return true
  return trimmed.startsWith('/') || trimmed.startsWith('http://') || trimmed.startsWith('https://')
}

/** 提交前校验核心必填字段与媒体链接协议合法性。 */
export function validateStudioForm(form: StudioFormState): string | null {
  if (!form.name.trim()) {
    return '请填写角色名称后再保存或发布'
  }
  if (!isAllowedMediaUrl(form.avatar_url)) {
    return '封面图地址仅支持站内路径或 http/https 链接'
  }
  if (!isAllowedMediaUrl(form.banner_url)) {
    return '横幅图地址仅支持站内路径或 http/https 链接'
  }
  return null
}

function sanitizeAlternateGreetings(items: ReadonlyArray<AlternateGreetingItem>): string[] {
  return items
    .map((item) => item.text.trim())
    .filter((text) => text.length > 0)
    .slice(0, MAX_ALT_GREETINGS)
}

/** 将创作工坊表单转换为新建角色卡 API 请求载荷。 */
export function formToCreateRequest(
  form: StudioFormState,
  status: CreatorEditableStatus,
): ApiSchema<'CharacterCreateRequest'> {
  return {
    name: form.name.trim(),
    tagline: form.tagline.trim(),
    category: form.category.trim() || 'fantasy',
    spec_version: form.spec_version,
    character_version: form.character_version.trim() || '1.0.0',
    is_nsfw: form.is_nsfw,
    tags: form.tags.slice(0, MAX_STUDIO_TAGS),
    avatar_url: form.avatar_url.trim(),
    banner_url: form.banner_url.trim(),
    description: form.description,
    personality: form.personality,
    scenario: form.scenario,
    first_message: form.first_message,
    alternate_greetings: sanitizeAlternateGreetings(form.alternate_greetings),
    example_dialogues: form.example_dialogues,
    system_prompt: form.system_prompt,
    post_history_instructions: form.post_history_instructions,
    creator_notes: form.creator_notes,
    prologue_html: form.prologue_html,
    status,
  }
}

/** 将创作工坊表单转换为更新自有角色卡 API 请求载荷。 */
export function formToUpdateRequest(form: StudioFormState): ApiSchema<'CharacterUpdateRequest'> {
  return {
    name: form.name.trim(),
    tagline: form.tagline.trim(),
    category: form.category.trim() || 'fantasy',
    spec_version: form.spec_version,
    character_version: form.character_version.trim() || '1.0.0',
    is_nsfw: form.is_nsfw,
    tags: form.tags.slice(0, MAX_STUDIO_TAGS),
    avatar_url: form.avatar_url.trim(),
    banner_url: form.banner_url.trim(),
    description: form.description,
    personality: form.personality,
    scenario: form.scenario,
    first_message: form.first_message,
    alternate_greetings: sanitizeAlternateGreetings(form.alternate_greetings),
    example_dialogues: form.example_dialogues,
    system_prompt: form.system_prompt,
    post_history_instructions: form.post_history_instructions,
    creator_notes: form.creator_notes,
    prologue_html: form.prologue_html,
  }
}
