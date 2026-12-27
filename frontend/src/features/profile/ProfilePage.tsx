import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowRight,
  Award,
  Check,
  Copy,
  History,
  KeyRound,
  LogIn,
  LogOut,
  Pencil,
  ShieldCheck,
  Sparkles,
  UserPlus,
  Users,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge, Skeleton, SurfaceCard } from '@/components/primitives/Card'
import { ConfirmDialog } from '@/components/primitives/ConfirmDialog'
import { ProfileEditSheet } from '@/features/profile/ProfileEditSheet'
import { WalletCheckinCard } from '@/features/profile/WalletCheckinCard'
import { WalletLedgerPanel } from '@/features/profile/WalletLedgerPanel'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { claimDailyCheckin, fetchMyInvites, fetchMyProfile, fetchWalletBalance } from '@/services/userWalletApi'
import { useAuthStore } from '@/stores/authStore'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { createIdempotencyKey } from '@/utils/idempotency'
import { formatDateTime } from '@/utils/sanitize'

const XP_STEP_PER_LEVEL = 1000
const XP_SEGMENTS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10] as const

const GUEST_BENEFITS: ReadonlyArray<{ title: string; description: string }> = [
  {
    title: 'CSO 双币钱包与每日签到',
    description: '实时管理星元与月华余额，每日签到领 50 星元，连续满 7 天额外加赠 50 星元。',
  },
  {
    title: '不可变资金流水账本',
    description: '每笔对话结算、打赏与签到均按行锁事务只追加落账，支持按币种筛选核对。',
  },
  {
    title: '专属邀请激励与双轨成长',
    description: '分享专属邀请码解锁星元奖励，同时累计玩家探索与创作者作品双轨等级经验。',
  },
]

function GrowthTrackCard({
  label,
  level,
  xp,
  accent,
}: {
  label: string
  level: number
  xp: number
  accent: 'amber' | 'silver'
}) {
  const filled = Math.min(10, Math.round(((Math.max(0, xp) % XP_STEP_PER_LEVEL) / XP_STEP_PER_LEVEL) * 10))
  return (
    <div className="flex flex-col gap-2 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3.5">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-xs text-[var(--naro-text-muted)]">{label}</span>
        <span
          className={cn(
            'text-xs font-semibold tabular-nums',
            accent === 'amber' ? 'text-[var(--naro-amber-bright)]' : 'text-[var(--naro-text)]',
          )}
        >
          Lv.{level}
        </span>
      </div>
      <div className="text-sm font-semibold tabular-nums text-[var(--naro-text)]">{xp.toLocaleString('zh-CN')} XP</div>
      <div className="grid grid-cols-10 gap-1" aria-hidden="true">
        {XP_SEGMENTS.map((seg) => (
          <span
            key={seg}
            className={cn(
              'h-1.5 rounded-full',
              seg <= filled ? (accent === 'amber' ? 'bg-[var(--naro-amber)]' : 'bg-zinc-200') : 'bg-white/[0.08]',
            )}
          />
        ))}
      </div>
    </div>
  )
}

/**
 * C 端个人中心与 CSO 双币钱包主视图：
 * 未登录展示暗夜暖金权益说明与登录主 CTA；已登录采用 12 列均衡 Bento Grid 呈现档案成长、双币钱包签到、邀请激励与不可变资金流水。
 */
export function ProfilePage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const user = useAuthStore((state) => state.user)
  const accessToken = useAuthStore((state) => state.accessToken)
  const setUser = useAuthStore((state) => state.setUser)
  const openAuthModal = useAuthStore((state) => state.openAuthModal)
  const logout = useAuthStore((state) => state.logout)

  const [editOpen, setEditOpen] = useState(false)
  const [logoutConfirmOpen, setLogoutConfirmOpen] = useState(false)
  const [loggingOut, setLoggingOut] = useState(false)
  const [copiedCode, setCopiedCode] = useState(false)

  const isAuthenticated = Boolean(user || accessToken)

  const meQuery = useQuery({
    queryKey: queryKeys.me(),
    queryFn: ({ signal }) => fetchMyProfile(signal),
    enabled: isAuthenticated,
    initialData: user ?? undefined,
  })
  const walletQuery = useQuery({
    queryKey: queryKeys.wallet(),
    queryFn: ({ signal }) => fetchWalletBalance(signal),
    enabled: isAuthenticated,
  })
  const invitesQuery = useQuery({
    queryKey: queryKeys.myInvites(),
    queryFn: ({ signal }) => fetchMyInvites(signal),
    enabled: isAuthenticated,
  })

  useEffect(() => {
    if (meQuery.data) setUser(meQuery.data)
  }, [meQuery.data, setUser])

  const checkinMutation = useMutation({
    mutationFn: () => claimDailyCheckin(createIdempotencyKey('checkin')),
    onSuccess: async (result) => {
      queryClient.setQueryData<ApiSchema<'WalletBalanceData'>>(queryKeys.wallet(), (prev) => ({
        user_id: prev?.user_id ?? user?.user_id ?? '',
        version: (prev?.version ?? 0) + 1,
        star_coins: result.star_coins_balance,
        moon_gems: prev?.moon_gems ?? user?.moon_gems ?? 0,
        checked_in_today: true,
        consecutive_checkin_days: result.consecutive_days,
      }))
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.wallet() }),
        queryClient.invalidateQueries({ queryKey: queryKeys.walletTransactions() }),
        queryClient.invalidateQueries({ queryKey: queryKeys.me() }),
      ])
      const xpText = result.player_xp_gained ? `、+${result.player_xp_gained} 玩家经验` : ''
      const prefix = result.is_streak_bonus
        ? `连续签到第 ${result.consecutive_days} 天！触发满 7 天额外奖励，`
        : '签到成功！'
      toast.success(`${prefix}获得 +${result.reward_star_coins} 星元${xpText}`)
    },
    onError: (err) => toast.error(extractErrorMessage(err, '每日签到失败，请稍后重试')),
  })

  const handleCopyInviteCode = async (code: string) => {
    if (!code) return
    try {
      if (typeof navigator === 'undefined' || !navigator.clipboard?.writeText) {
        throw new Error('当前环境不支持自动复制')
      }
      await navigator.clipboard.writeText(code)
      setCopiedCode(true)
      toast.success('专属邀请码已复制到剪贴板')
      window.setTimeout(() => setCopiedCode(false), 1800)
    } catch {
      toast.error('无法自动复制，请手动选中邀请码复制')
    }
  }

  const handleConfirmLogout = async () => {
    setLoggingOut(true)
    try {
      await logout()
      setLogoutConfirmOpen(false)
      toast.success('已安全退出当前账号')
    } finally {
      setLoggingOut(false)
    }
  }

  if (!isAuthenticated) {
    return (
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-6">
        <SurfaceCard className="p-6 md:p-8">
          <div className="flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
            <div className="flex min-w-0 flex-col gap-3">
              <Badge tone="amber" className="w-fit">
                <Sparkles className="h-3 w-3" aria-hidden="true" />
                叙梦 Naro · 个人中心与 CSO 钱包
              </Badge>
              <h1 className="m-0 text-2xl font-semibold tracking-tight text-[var(--naro-text)] md:text-3xl">
                登录解锁你的星元账本与成长档案
              </h1>
              <p className="m-0 max-w-2xl text-sm leading-relaxed text-[var(--naro-text-secondary)]">
                登录后可实时查看星元与月华余额、参与连续 7 天签到礼遇、追踪不可变资金流水，并同步历史会话与创作工坊。
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2.5">
              <Button variant="primary" size="lg" onClick={() => openAuthModal('login')}>
                <LogIn className="h-4 w-4" aria-hidden="true" />
                登录 / 注册
              </Button>
              <Button variant="amber" size="lg" onClick={() => openAuthModal('register')}>
                <UserPlus className="h-4 w-4" aria-hidden="true" />
                注册领初始星元
              </Button>
            </div>
          </div>
        </SurfaceCard>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {GUEST_BENEFITS.map((item) => (
            <SurfaceCard key={item.title} className="flex flex-col gap-2">
              <div className="flex items-center gap-2 text-sm font-semibold text-[var(--naro-text)]">
                <ShieldCheck className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                <span>{item.title}</span>
              </div>
              <p className="m-0 text-xs leading-relaxed text-[var(--naro-text-secondary)]">{item.description}</p>
            </SurfaceCard>
          ))}
        </div>
      </div>
    )
  }

  const activeProfile = meQuery.data ?? user
  if (!activeProfile) {
    return (
      <div className="mx-auto grid w-full max-w-7xl grid-cols-1 gap-5 lg:grid-cols-12" aria-busy="true">
        <Skeleton className="h-64 lg:col-span-5" />
        <Skeleton className="h-64 lg:col-span-7" />
        <Skeleton className="h-72 lg:col-span-4" />
        <Skeleton className="h-72 lg:col-span-8" />
      </div>
    )
  }

  const inviteCode = invitesQuery.data?.invite_code ?? activeProfile.invite_code
  const rewardPerInvite = invitesQuery.data?.reward_per_invite ?? 100
  const inviteStats = [
    { label: '已邀好友', value: `${invitesQuery.data?.invited_count ?? 0} 人`, tone: 'text-[var(--naro-text)]' },
    { label: '单次奖励', value: `+${rewardPerInvite}`, tone: 'text-[var(--naro-amber-bright)]' },
    {
      label: '累计星元',
      value: `+${(invitesQuery.data?.total_reward_star_coins ?? 0).toLocaleString('zh-CN')}`,
      tone: 'text-[var(--naro-success)]',
    },
  ]

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h1 className="m-0 text-xl font-semibold tracking-tight text-[var(--naro-text)] md:text-2xl">
            个人中心与 CSO 钱包
          </h1>
          <p className="m-0 text-xs text-[var(--naro-text-muted)]">
            账号创建于 {formatDateTime(activeProfile.created_at)} · 双币余额与只追加流水实时同步
          </p>
        </div>
        {activeProfile.vip_level > 0 ? <Badge tone="amber">VIP {activeProfile.vip_level}</Badge> : null}
      </header>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <SurfaceCard className="flex flex-col justify-between gap-5 lg:col-span-5">
          <div className="flex flex-col gap-4">
            <div className="flex items-start gap-4">
              <div className="flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-2xl border border-amber-400/30 bg-[var(--naro-amber-soft)] text-xl font-semibold text-[var(--naro-amber-bright)]">
                {activeProfile.avatar_url ? (
                  <img
                    src={activeProfile.avatar_url}
                    alt={activeProfile.username}
                    className="h-full w-full object-cover"
                  />
                ) : (
                  <span aria-hidden="true">{(activeProfile.username || 'N').slice(0, 1).toUpperCase()}</span>
                )}
              </div>
              <div className="flex min-w-0 flex-1 flex-col gap-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="m-0 truncate text-lg font-semibold text-[var(--naro-text)]">
                    {activeProfile.username}
                  </h2>
                  {activeProfile.badges?.slice(0, 2).map((badge) => (
                    <Badge key={badge} tone="amber">
                      <Award className="h-3 w-3" aria-hidden="true" />
                      {badge}
                    </Badge>
                  ))}
                </div>
                <span className="truncate text-xs text-[var(--naro-text-muted)]">{activeProfile.email}</span>
                <p className="m-0 line-clamp-2 text-xs leading-relaxed text-[var(--naro-text-secondary)]">
                  {activeProfile.bio?.trim() || '暂未填写个人简介，点击编辑资料完善你的叙梦名片。'}
                </p>
              </div>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <GrowthTrackCard
                label="玩家成长"
                level={activeProfile.player_level}
                xp={activeProfile.player_xp}
                accent="amber"
              />
              <GrowthTrackCard
                label="创作者成长"
                level={activeProfile.creator_level}
                xp={activeProfile.creator_xp}
                accent="silver"
              />
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2 border-t border-white/[0.06] pt-4">
            <Button variant="primary" size="sm" onClick={() => setEditOpen(true)}>
              <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
              编辑资料
            </Button>
            <Button variant="ghost" size="sm" onClick={() => openAuthModal('change-password')}>
              <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
              修改密码
            </Button>
            <Button variant="danger" size="sm" onClick={() => setLogoutConfirmOpen(true)}>
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              退出登录
            </Button>
          </div>
        </SurfaceCard>

        <WalletCheckinCard
          className="lg:col-span-7"
          starCoins={walletQuery.data?.star_coins ?? activeProfile.star_coins}
          moonGems={walletQuery.data?.moon_gems ?? activeProfile.moon_gems}
          checkedInToday={Boolean(walletQuery.data?.checked_in_today)}
          consecutiveDays={walletQuery.data?.consecutive_checkin_days ?? 0}
          checkingIn={checkinMutation.isPending}
          onCheckin={() => checkinMutation.mutate()}
        />

        <SurfaceCard className="flex flex-col justify-between gap-4 lg:col-span-4">
          <div className="flex flex-col gap-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Users className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                <h2 className="m-0 text-base font-semibold text-[var(--naro-text)]">专属邀请激励</h2>
              </div>
              <Badge tone="amber" className="tabular-nums">
                +{rewardPerInvite} 星元/人
              </Badge>
            </div>
            <div className="flex items-center justify-between gap-2 rounded-xl border border-amber-400/25 bg-amber-500/[0.05] px-3.5 py-3">
              <div className="flex min-w-0 flex-col gap-0.5">
                <span className="text-[11px] text-[var(--naro-text-muted)]">我的专属邀请码</span>
                <span className="truncate font-mono text-base font-semibold tracking-widest text-[var(--naro-amber-bright)]">
                  {inviteCode}
                </span>
              </div>
              <Button variant="ghost" size="sm" onClick={() => void handleCopyInviteCode(inviteCode)}>
                {copiedCode ? (
                  <Check className="h-3.5 w-3.5 text-[var(--naro-success)]" aria-hidden="true" />
                ) : (
                  <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                {copiedCode ? '已复制' : '复制'}
              </Button>
            </div>
            <div className="grid grid-cols-3 gap-2 tabular-nums">
              {inviteStats.map((stat) => (
                <div
                  key={stat.label}
                  className="flex flex-col gap-0.5 rounded-xl border border-white/[0.07] bg-white/[0.02] p-3"
                >
                  <span className="text-[11px] text-[var(--naro-text-muted)]">{stat.label}</span>
                  <span className={cn('text-base font-semibold', stat.tone)}>{stat.value}</span>
                </div>
              ))}
            </div>
            {invitesQuery.data?.invited_by_code ? (
              <p className="m-0 text-xs text-[var(--naro-text-muted)]">
                注册绑定邀请码：
                <span className="font-mono text-[var(--naro-text-secondary)]">{invitesQuery.data.invited_by_code}</span>
              </p>
            ) : null}
          </div>
          <div className="flex flex-col gap-2 border-t border-white/[0.06] pt-4">
            <Button variant="ghost" size="md" className="w-full justify-between" onClick={() => navigate('/studio')}>
              <span className="inline-flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                进入创作工坊
              </span>
              <ArrowRight className="h-4 w-4 text-[var(--naro-text-muted)]" aria-hidden="true" />
            </Button>
            <Button variant="ghost" size="md" className="w-full justify-between" onClick={() => navigate('/history')}>
              <span className="inline-flex items-center gap-2">
                <History className="h-4 w-4 text-[var(--naro-text-secondary)]" aria-hidden="true" />
                管理历史会话
              </span>
              <ArrowRight className="h-4 w-4 text-[var(--naro-text-muted)]" aria-hidden="true" />
            </Button>
          </div>
        </SurfaceCard>

        <WalletLedgerPanel enabled={isAuthenticated} className="lg:col-span-8" />
      </div>

      <ProfileEditSheet open={editOpen} onOpenChange={setEditOpen} profile={activeProfile} />
      <ConfirmDialog
        open={logoutConfirmOpen}
        onOpenChange={setLogoutConfirmOpen}
        title="确认退出登录"
        description="退出后将清除当前浏览器的访问凭证与本地缓存，确认要退出当前账号吗？"
        confirmLabel="退出登录"
        destructive
        loading={loggingOut}
        onConfirm={handleConfirmLogout}
      />
    </div>
  )
}
