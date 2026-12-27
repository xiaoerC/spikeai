import { expect, type Page, test } from '@playwright/test'

const VIEWPORTS = [
  { name: 'mobile-390x844', width: 390, height: 844, expectMobileNav: true },
  { name: 'tablet-768x1024', width: 768, height: 1024, expectMobileNav: false },
  { name: 'desktop-1440x900', width: 1440, height: 900, expectMobileNav: false },
] as const

const MOCK_CHARACTER_ID = '11111111-1111-4111-8111-111111111111'
const MOCK_CREATOR_ID = '22222222-2222-4222-8222-222222222222'

async function stubPublicMarketApi(page: Page): Promise<void> {
  const sampleItem = {
    id: MOCK_CHARACTER_ID,
    creator_id: MOCK_CREATOR_ID,
    creator_username: '曜石编剧',
    creator_avatar_url: '',
    name: '雾港守夜人·林渊',
    tagline: '在永恒细雨的工业港湾里记录每一段失落记忆。',
    category: 'suspense',
    avatar_url: '',
    tags: ['悬疑', '慢热', '群像'],
    spec_version: 'v3',
    is_nsfw: false,
    status: 'published',
    metrics: {
      view_count: 1280,
      chat_count: 342,
      message_count: 8910,
      like_count: 210,
      favorite_count: 145,
      comment_count: 18,
      rating_count: 26,
      average_rating: 4.8,
      tip_total_coins: 1200,
      hot_score: 96.4,
    },
    published_at: '2026-12-20T08:00:00Z',
    created_at: '2026-12-20T08:00:00Z',
  }

  await page.route('**/api/v1/characters**', async (route) => {
    const url = route.request().url()
    if (url.includes(`/characters/${MOCK_CHARACTER_ID}/comments`)) {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          code: 0,
          message: 'ok',
          data: { items: [], total: 0, page: 1, page_size: 20, has_more: false },
        }),
      })
      return
    }
    if (url.includes(`/characters/${MOCK_CHARACTER_ID}`)) {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          code: 0,
          message: 'ok',
          data: {
            ...sampleItem,
            banner_url: '',
            description: '驻守雾港三号灯塔的旧档案管理员，习惯在雨夜整理匿名来信。',
            personality: '克制、敏锐、言辞温和却极具观察力。',
            scenario: '午夜钟声敲响，你在湿冷的石阶尽头推开了灯塔铁门。',
            first_message: '「雨越下越大了。把披风挂在门边吧——你带来的那封信，我等了三年。」',
            alternate_greetings: ['「今夜雾港停航，能走到灯塔下的人只有两种：迷路者，或债主。」'],
            example_dialogues: '',
            system_prompt: '',
            post_history_instructions: '',
            creator_notes: '建议慢节奏展开对话。',
            prologue_html: '<section><h3>雾港夜报</h3><p>午夜灯塔火光重燃。</p></section>',
            extensions: {},
            character_version: '1.0.0',
            review_note: '',
            updated_at: '2026-12-20T08:00:00Z',
            creator: {
              user_id: MOCK_CREATOR_ID,
              username: '曜石编剧',
              avatar_url: '',
              bio: '悬疑与暗黑奇幻创作者',
              creator_level: 3,
              follower_count: 64,
            },
            viewer_interaction: {
              is_liked: false,
              is_favorited: false,
              rating: null,
              is_following_creator: false,
            },
            world_book_id: null,
            world_book_entry_count: 0,
          },
        }),
      })
      return
    }
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        code: 0,
        message: 'ok',
        data: { items: [sampleItem], total: 1, page: 1, page_size: 20, has_more: false },
      }),
    })
  })
}

test.describe('叙梦 Naro C 端三视口零横向溢出与核心社区闭环测试', () => {
  for (const vp of VIEWPORTS) {
    test(`${vp.name}: 角色广场、详情页与核心路由零横向溢出且零运行异常`, async ({ page }) => {
      const pageErrors: string[] = []
      page.on('pageerror', (err) => {
        pageErrors.push(err.message)
      })

      await stubPublicMarketApi(page)
      await page.setViewportSize({ width: vp.width, height: vp.height })
      await page.goto('/')

      await expect(page.getByRole('heading', { name: /叙梦 Naro/ })).toBeVisible()
      await expect(page.getByText('雾港守夜人·林渊')).toBeVisible()

      const assertNoOverflow = async (routeLabel: string) => {
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
        )
        expect(overflow, `${vp.name} 在 ${routeLabel} 存在横向溢出`).toBe(false)
      }

      await assertNoOverflow('/')

      if (vp.expectMobileNav) {
        await expect(page.getByRole('navigation', { name: '移动端底部导航' })).toBeVisible()
      } else {
        await expect(page.getByRole('complementary', { name: '主导航侧边栏' })).toBeVisible()
      }

      // 进入角色详情页核验双栏/单栏自适应与安全序言渲染
      await page.getByText('雾港守夜人·林渊').click()
      await expect(page).toHaveURL(new RegExp(`/characters/${MOCK_CHARACTER_ID}`))
      await expect(page.getByText('雾港夜报')).toBeVisible()
      await assertNoOverflow('/characters/:id')

      // 遍历其余核心路由核验无横向溢出
      for (const routePath of ['/studio', '/history', '/profile', '/chat']) {
        await page.goto(routePath)
        await page.waitForLoadState('networkidle')
        await assertNoOverflow(routePath)
      }

      expect(pageErrors).toEqual([])
    })
  }

  test('desktop-1440x900: 对话工作台 SSE 推流、CSP 无同源沙箱与统一 Inspector 闭环', async ({ page }) => {
    const pageErrors: string[] = []
    page.on('pageerror', (err) => {
      pageErrors.push(err.message)
    })

    const sessionId = '33333333-3333-4333-8333-333333333333'
    const branchId = '44444444-4444-4444-8444-444444444444'
    const userId = '55555555-5555-4555-8555-555555555555'

    await page.addInitScript(() => {
      if (window.top !== window) return
      window.localStorage.setItem(
        'spikeai_client_session_v2',
        JSON.stringify({ accessToken: 'e2e-test-access', refreshToken: 'e2e-test-refresh' }),
      )
    })

    await page.route('**/api/v1/users/me', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          code: 0,
          message: 'ok',
          data: {
            user_id: userId,
            email: 'e2e@example.com',
            username: '旅人阿夜',
            avatar_url: '',
            bio: '',
            vip_level: 0,
            player_level: 2,
            player_xp: 200,
            creator_level: 1,
            creator_xp: 0,
            badges: [],
            invite_code: 'NARO2026',
            star_coins: 500,
            moon_gems: 10,
            created_at: '2026-12-20T08:00:00Z',
          },
        }),
      })
    })

    await page.route('**/api/v1/wallet/balance', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          code: 0,
          message: 'ok',
          data: {
            user_id: userId,
            star_coins: 500,
            moon_gems: 10,
            version: 1,
            checked_in_today: false,
            consecutive_checkin_days: 2,
          },
        }),
      })
    })

    await page.route(`**/api/v1/chat/sessions/${sessionId}`, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          code: 0,
          message: 'ok',
          data: {
            id: sessionId,
            user_id: userId,
            character_id: MOCK_CHARACTER_ID,
            title: '雾港灯塔之夜',
            active_branch_id: branchId,
            model_id: '66666666-6666-4666-8666-666666666666',
            preset_id: null,
            mounted_worldbook_ids: [],
            message_count: 1,
            is_pinned: false,
            is_archived: false,
            created_at: '2026-12-20T08:00:00Z',
            updated_at: '2026-12-20T08:00:00Z',
            character: { id: MOCK_CHARACTER_ID, name: '雾港守夜人·林渊', avatar_url: '', tagline: '' },
            branches: [
              {
                id: branchId,
                session_id: sessionId,
                name: '主线剧情',
                is_default: true,
                status: 'active',
                created_at: '2026-12-20T08:00:00Z',
              },
            ],
            control_panel: {
              session_id: sessionId,
              user_name: '旅人阿夜',
              user_persona: '',
              custom_prompt: '',
              variables: {},
              memory_blocks: [],
              text_replacements: [],
              bgm_enabled: true,
              tts_voice: 'zh-CN-XiaoxiaoNeural',
              version: 1,
            },
          },
        }),
      })
    })

    let turnCount = 1
    await page.route(`**/api/v1/chat/sessions/${sessionId}/messages**`, async (route) => {
      const items = [
        {
          id: '77777777-7777-4777-8777-777777777771',
          session_id: sessionId,
          branch_id: branchId,
          parent_message_id: null,
          role: 'assistant',
          content: '夜雨落在灯塔石阶上。\n```html-card\n<div class="status">灯塔状态：点亮</div>\n```',
          thinking_content: '',
          status: 'completed',
          created_at: '2026-12-20T08:00:00Z',
        },
      ]
      if (turnCount > 1) {
        items.push({
          id: '77777777-7777-4777-8777-777777777772',
          session_id: sessionId,
          branch_id: branchId,
          parent_message_id: items[0].id,
          role: 'assistant',
          content: '林渊推开木门，将旧信递到了你手中。',
          thinking_content: '结合雾港线索展开回应',
          status: 'completed',
          created_at: '2026-12-20T08:01:00Z',
        })
      }
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          code: 0,
          message: 'ok',
          data: {
            session_id: sessionId,
            branch_id: branchId,
            head_message_id: items[items.length - 1].id,
            messages: items,
          },
        }),
      })
    })

    await page.route(`**/api/v1/chat/sessions/${sessionId}/narrative-state`, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          code: 0,
          message: 'ok',
          data: {
            session_id: sessionId,
            branch_id: branchId,
            turn_count: turnCount,
            time_location: { location: '三号灯塔', weather: '细雨' },
            protagonist: { name: '旅人阿夜', health: 92, energy: 85, mood: '警觉', buffs: [] },
            relationships: [],
            inventory: [],
            quests: [],
            events: [],
            version: 1,
          },
        }),
      })
    })

    await page.route('**/api/v1/llm/models', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          code: 0,
          message: 'ok',
          data: {
            total: 1,
            items: [
              {
                id: '66666666-6666-4666-8666-666666666666',
                model_key: 'deepseek-chat',
                display_name: 'DeepSeek 叙事标准版',
                tier: 'standard',
                currency: 'star',
                cost_per_turn: 10,
                context_window: 65536,
                max_output_tokens: 4096,
                supports_reasoning: true,
                metrics: {
                  ttft_ms: 420,
                  success_rate: 0.992,
                  truncation_rate: 0.01,
                  load_level: 'low',
                  sample_count: 88,
                },
              },
            ],
          },
        }),
      })
    })

    await page.route('**/api/v1/tts/voices', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ code: 0, message: 'ok', data: { items: [], total: 0 } }),
      })
    })

    await page.route(`**/api/v1/chat/sessions/${sessionId}/stream`, async (route) => {
      turnCount = 2
      const sseBody = [
        `event: meta\ndata: {"stream_id":"run_e2e_1","session_id":"${sessionId}","user_message_id":"u1","assistant_message_id":"a1","hit_worldbook_ids":[]}\n\n`,
        'event: delta\ndata: {"delta":"林渊推开木门，将旧信递到了你手中。","seq":1}\n\n',
        'event: done\ndata: {"assistant_message_id":"a1","finish_reason":"stop","usage":{"prompt_tokens":20,"completion_tokens":16}}\n\n',
      ].join('')
      await route.fulfill({
        status: 200,
        contentType: 'text/event-stream; charset=utf-8',
        body: sseBody,
      })
    })

    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto(`/chat/${sessionId}`)

    await expect(page.getByText('夜雨落在灯塔石阶上。')).toBeVisible()

    // 验证自定义 HTML 卡片隔离运行在无 allow-same-origin 的 sandbox iframe 中
    const sandboxIframe = page.locator('iframe[sandbox="allow-scripts"]').first()
    await expect(sandboxIframe).toBeVisible()
    const sandboxAttr = await sandboxIframe.getAttribute('sandbox')
    expect(sandboxAttr).toBe('allow-scripts')
    expect(sandboxAttr).not.toContain('allow-same-origin')

    // 验证统一右侧工作台可打开并展示 6-Tab 状态机
    await page.getByRole('button', { name: '工作台', exact: true }).click()
    await expect(page.getByRole('complementary', { name: '统一右侧叙事检视工作台' })).toBeVisible()

    // 发起一条模拟 SSE 推流对话并确认落盘回显
    const input = page.locator('textarea').first()
    await input.fill('我递出那封密封的旧信')
    await input.press('Enter')
    await expect(page.getByText('林渊推开木门，将旧信递到了你手中。')).toBeVisible()

    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
    )
    expect(overflow).toBe(false)
    expect(pageErrors).toEqual([])
  })
})
