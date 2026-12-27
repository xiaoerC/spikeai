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
})
