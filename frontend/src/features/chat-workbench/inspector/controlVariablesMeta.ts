/**
 * 38 项对话主控台变量的中文元数据、逻辑分组与默认基线定义。
 * 所有键名严格对齐后端 `DEFAULT_CONTROL_VARIABLES` 契约，供主控台编辑器动态渲染控件。
 */

export type ControlVariableValue = boolean | number | string
export type ControlVariableGroupKey = 'style' | 'pacing' | 'drama' | 'npc_world' | 'state_quality'
export type ControlVariableInputType = 'boolean' | 'number' | 'select' | 'text'

export interface ControlVariableGroupMeta {
  key: ControlVariableGroupKey
  label: string
  description: string
}

export interface ControlVariableOption {
  value: string
  label: string
}

export interface ControlVariableMeta {
  key: string
  label: string
  description: string
  group: ControlVariableGroupKey
  inputType: ControlVariableInputType
  defaultValue: ControlVariableValue
  min?: number
  max?: number
  step?: number
  unit?: string
  options?: readonly ControlVariableOption[]
  placeholder?: string
}

function selectVar(
  key: string,
  label: string,
  description: string,
  group: ControlVariableGroupKey,
  defaultValue: string,
  options: readonly ControlVariableOption[],
): ControlVariableMeta {
  return { key, label, description, group, inputType: 'select', defaultValue, options }
}

function numVar(
  key: string,
  label: string,
  description: string,
  group: ControlVariableGroupKey,
  defaultValue: number,
  min = 0,
  max = 100,
  step = 5,
  unit?: string,
): ControlVariableMeta {
  return { key, label, description, group, inputType: 'number', defaultValue, min, max, step, unit }
}

function boolVar(
  key: string,
  label: string,
  description: string,
  group: ControlVariableGroupKey,
  defaultValue: boolean,
): ControlVariableMeta {
  return { key, label, description, group, inputType: 'boolean', defaultValue }
}

function textVar(
  key: string,
  label: string,
  description: string,
  group: ControlVariableGroupKey,
  defaultValue: string,
  placeholder: string,
): ControlVariableMeta {
  return { key, label, description, group, inputType: 'text', defaultValue, placeholder }
}

export const CONTROL_VARIABLE_GROUPS: readonly ControlVariableGroupMeta[] = [
  { key: 'style', label: '文风与视角', description: '控制叙事文风、人称、时态、语域与感官细节' },
  { key: 'pacing', label: '节奏与篇幅', description: '调节推进速度、对话/动作/心理比重及字数区间' },
  { key: 'drama', label: '情感与冲突', description: '调节情感张力、冲突烈度、幽默悬疑与反转频率' },
  { key: 'npc_world', label: '角色与世界规则', description: '约束防 OOC、玩家主导权、NPC 互动与因果真实感' },
  { key: 'state_quality', label: '状态机与禁词控制', description: '控制 6-Tab 状态同步、推理深度、防重复与禁词清单' },
] as const

export const CONTROL_VARIABLES_META: readonly ControlVariableMeta[] = [
  // 文风与视角 (6)
  selectVar('writing_style', '叙事文风', '整体行文基调与镜头呈现方式', 'style', 'cinematic', [
    { value: 'cinematic', label: '电影镜头感' },
    { value: 'literary', label: '文学精雕' },
    { value: 'poetic', label: '诗意抒情' },
    { value: 'minimalist', label: '极简克制' },
    { value: 'dramatic', label: '戏剧张力' },
    { value: 'pulp', label: '通俗畅快' },
  ]),
  selectVar('narrative_perspective', '叙事视角', '正文中对玩家角色与旁白的称谓视角', 'style', 'second_person', [
    { value: 'second_person', label: '第二人称（你）' },
    { value: 'first_person', label: '第一人称（我）' },
    { value: 'third_person_limited', label: '第三人称限知' },
    { value: 'third_person_omniscient', label: '第三人称全知' },
  ]),
  selectVar('tense_style', '叙事时态', '正文叙述所采用的时间视角基准', 'style', 'present', [
    { value: 'present', label: '现在时（即时沉浸）' },
    { value: 'past', label: '过去时（小说回顾）' },
    { value: 'mixed', label: '弹性切换' },
  ]),
  selectVar('language_register', '语体与语域', '遣词造句的时代感与文学语域倾向', 'style', 'modern_literary', [
    { value: 'modern_literary', label: '现代文学' },
    { value: 'colloquial', label: '自然口语' },
    { value: 'classical_elegance', label: '古风雅致' },
    { value: 'noir_gritty', label: '暗黑硬派' },
    { value: 'light_novel', label: '轻小说感' },
  ]),
  numVar('metaphor_density', '隐喻与意象密度', '修辞比喻与氛围意象的出现频率（0–100）', 'style', 50),
  numVar('sensory_detail_level', '五感描写粒度', '光影、声音、气味与触觉等感官细腻度（0–100）', 'style', 70),

  // 节奏与篇幅 (6)
  selectVar('pacing_speed', '剧情推进节奏', '单轮回复推进事件与时间跨度的快慢', 'pacing', 'balanced', [
    { value: 'slow', label: '慢热细腻' },
    { value: 'balanced', label: '均衡自然' },
    { value: 'fast', label: '紧凑明快' },
  ]),
  numVar('dialogue_density', '对话占比密度', '角色台词与旁白叙述之间的比例权重（0–100）', 'pacing', 60),
  numVar('action_description_level', '动作与调度描写', '肢体微动作、走位与镜头调度刻画深度（0–100）', 'pacing', 65),
  numVar('inner_monologue_level', '内心独白比重', '人物潜台词、心理波动与思绪展露程度（0–100）', 'pacing', 55),
  numVar('min_output_chars', '单轮最短字数', '模型单次回复建议下限字数', 'pacing', 240, 50, 4000, 20, '字'),
  numVar('max_output_chars', '单轮最长字数', '模型单次回复建议上限字数', 'pacing', 1200, 100, 8000, 50, '字'),

  // 情感与冲突 (6)
  numVar('emotional_tension', '情感张力', '角色间情绪拉扯与情感共鸣烈度（0–100）', 'drama', 60),
  numVar('conflict_intensity', '戏剧冲突烈度', '立场对立、危机压力与矛盾爆发强度（0–100）', 'drama', 50),
  numVar('romance_subtlety', '浪漫含蓄度', '越高越偏向克制暧昧与留白，越低越直白（0–100）', 'drama', 70),
  numVar('humor_level', '幽默调剂强度', '冷幽默、反差笑点与轻松互动的权重（0–100）', 'drama', 25),
  numVar('suspense_level', '悬疑氛围浓度', '谜团留白、不安预兆与信息差营造强度（0–100）', 'drama', 50),
  selectVar('plot_twist_frequency', '剧情反转频率', '突发变故与意料之外转折的触发倾向', 'drama', 'low', [
    { value: 'none', label: '极少反转' },
    { value: 'low', label: '偶发反转' },
    { value: 'medium', label: '适度反转' },
    { value: 'high', label: '高频反转' },
  ]),

  // 角色与世界规则 (11)
  boolVar('character_ooc_guard', '角色防 OOC 守护', '严格约束角色言行与性格底色一致，避免人设崩坏', 'npc_world', true),
  boolVar('respect_user_agency', '尊重玩家主导权', '严禁替玩家擅自决定动作、台词或内心抉择', 'npc_world', true),
  numVar(
    'proactive_npc_initiative',
    'NPC 主动推进意愿',
    '角色主动抛出话题或推进互动的积极度（0–100）',
    'npc_world',
    60,
  ),
  numVar(
    'npc_memory_persistence',
    'NPC 记忆保持权重',
    '强调角色回溯并呼应既定约定与互动细节（0–100）',
    'npc_world',
    80,
  ),
  boolVar(
    'allow_multi_npc_cast',
    '允许多 NPC 同场演绎',
    '允许路人、同伴或敌对配角按剧情自然介入当前场景',
    'npc_world',
    true,
  ),
  selectVar(
    'relationship_progression_rate',
    '关系演进速度',
    '好感度与羁绊状态随互动变化的自然节奏',
    'npc_world',
    'natural',
    [
      { value: 'slow', label: '细水长流' },
      { value: 'natural', label: '自然演进' },
      { value: 'fast', label: '迅速升温' },
    ],
  ),
  numVar(
    'world_logic_strictness',
    '世界观逻辑严谨度',
    '遵循设定边界、物理法则与阵营常识的严格程度（0–100）',
    'npc_world',
    80,
  ),
  boolVar('foreshadowing_enabled', '启用剧情伏笔', '允许在自然描写中埋设后续可回收的细节线索', 'npc_world', true),
  numVar(
    'environmental_reactivity',
    '环境互动反馈强度',
    '天气、地形与周围人群对玩家行为作出呼应的敏锐度（0–100）',
    'npc_world',
    70,
  ),
  numVar(
    'consequence_realism',
    '行动后果真实感',
    '冒险、失误或违约触发真实代价与连锁反应的强度（0–100）',
    'npc_world',
    75,
  ),
  selectVar(
    'time_progression_mode',
    '时间流逝模式',
    '剧情时钟随场景跳转或逐轮自然推进的规则',
    'npc_world',
    'scene_driven',
    [
      { value: 'scene_driven', label: '随场景推进' },
      { value: 'real_time', label: '写实渐进' },
      { value: 'paused', label: '暂停冻结' },
    ],
  ),

  // 状态机与禁词控制 (9)
  boolVar(
    'state_sync_enabled',
    '启用 6-Tab 状态机同步',
    '对话推进时自动提取并同步时空、主角、关系、背包与任务状态',
    'state_quality',
    true,
  ),
  numVar(
    'state_sync_interval',
    '状态同步间隔',
    '每隔多少轮触发一次结构化状态机同步',
    'state_quality',
    1,
    1,
    20,
    1,
    '回合',
  ),
  boolVar(
    'track_inventory_changes',
    '自动追踪背包变化',
    '角色拾取、消耗或装备物品时自动更新背包清单',
    'state_quality',
    true,
  ),
  boolVar(
    'track_quest_progress',
    '自动追踪任务进度',
    '剧情达成关键目标时自动更新任务列表与状态',
    'state_quality',
    true,
  ),
  selectVar(
    'reasoning_depth',
    '叙事推理深度',
    '回复前对角色动机、线索关联与潜台词的推演深度',
    'state_quality',
    'medium',
    [
      { value: 'low', label: '轻快直出' },
      { value: 'medium', label: '均衡推演' },
      { value: 'high', label: '深度推演' },
    ],
  ),
  numVar(
    'anti_repetition_strength',
    '反句式重复强度',
    '抑制连续段落复用相同句式、动作模板与起手词（0–100）',
    'state_quality',
    80,
  ),
  numVar(
    'cliche_avoidance_level',
    '去陈词滥调强度',
    '规避套话与刻板桥段，提升表达新鲜度（0–100）',
    'state_quality',
    75,
  ),
  textVar(
    'forbidden_phrases',
    '禁用词与禁句清单',
    '希望模型严格回避的口癖或套话，多个条目用逗号分隔',
    'state_quality',
    '',
    '例：不禁、嘴角勾起、眼底闪过一丝',
  ),
  selectVar(
    'ending_hook_style',
    '轮尾钩子风格',
    '每轮叙事结尾交还给玩家接续互动的收束方式',
    'state_quality',
    'open_prompt',
    [
      { value: 'open_prompt', label: '开放留白' },
      { value: 'action_choice', label: '行动抉择' },
      { value: 'cliffhanger', label: '悬念收束' },
      { value: 'calm_pause', label: '舒缓落幕' },
    ],
  ),
] as const

/** 38 项主控变量默认键值映射表，供缺省回填与重置使用。 */
export const DEFAULT_CONTROL_VARIABLES_MAP: Readonly<Record<string, ControlVariableValue>> = Object.fromEntries(
  CONTROL_VARIABLES_META.map((item) => [item.key, item.defaultValue]),
)
