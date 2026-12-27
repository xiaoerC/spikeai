import { KeyRound, LogIn, Sparkles, UserPlus } from 'lucide-react'
import { type FormEvent, useEffect, useState } from 'react'
import { toast } from 'sonner'
import { AdaptiveSheet } from '@/components/primitives/AdaptiveSheet'
import { Button } from '@/components/primitives/Button'
import { FieldLabel, Input } from '@/components/primitives/Input'
import { changeClientPassword, loginClient, registerClient } from '@/services/authApi'
import { extractErrorMessage } from '@/services/http'
import { appQueryClient } from '@/services/queryClient'
import { queryKeys } from '@/services/queryKeys'
import { type AuthModalMode, useAuthStore } from '@/stores/authStore'
import { cn } from '@/utils/cn'

const PASSWORD_RULE_RE = /^(?=.*[A-Za-z])(?=.*\d).{8,72}$/

const MODE_TITLES: Record<AuthModalMode, { title: string; subtitle: string }> = {
  login: {
    title: '登录叙梦 Naro',
    subtitle: '继续你的角色对话、剧情分支与创作者星元账本。',
  },
  register: {
    title: '创建叙梦账号',
    subtitle: '注册即获初始星元，填写好友邀请码双方均可获得额外奖励。',
  },
  'change-password': {
    title: '修改登录密码',
    subtitle: '修改成功后将立即吊销全端旧令牌，请使用新密码重新登录。',
  },
}

/**
 * 全局自适应认证弹窗（桌面居中 Modal，移动端手势 BottomSheet）。
 * 支持账号登录、邮箱注册（含邀请码）与已登录用户安全修改密码，零硬编码测试凭据。
 */
export function AuthModal() {
  const open = useAuthStore((s) => s.authModalOpen)
  const mode = useAuthStore((s) => s.authModalMode)
  const closeAuthModal = useAuthStore((s) => s.closeAuthModal)
  const setAuthModalMode = useAuthStore((s) => s.setAuthModalMode)
  const setSession = useAuthStore((s) => s.setSession)
  const clearSession = useAuthStore((s) => s.clearSession)

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [username, setUsername] = useState('')
  const [inviteCode, setInviteCode] = useState('')
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmNewPassword, setConfirmNewPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')

  useEffect(() => {
    if (!open) {
      setErrorMsg('')
      setPassword('')
      setCurrentPassword('')
      setNewPassword('')
      setConfirmNewPassword('')
    }
  }, [open])

  const handleSwitchMode = (nextMode: AuthModalMode) => {
    setErrorMsg('')
    setAuthModalMode(nextMode)
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setErrorMsg('')

    if (mode === 'login') {
      if (!email.trim() || !password) {
        setErrorMsg('请输入完整的邮箱与密码')
        return
      }
      setSubmitting(true)
      try {
        const result = await loginClient({ email: email.trim(), password })
        setSession(result)
        await appQueryClient.invalidateQueries({ queryKey: queryKeys.wallet() })
        await appQueryClient.invalidateQueries({ queryKey: queryKeys.me() })
        toast.success(`欢迎回来，${result.user.username}`)
      } catch (err) {
        setErrorMsg(extractErrorMessage(err, '登录失败，请检查邮箱或密码'))
      } finally {
        setSubmitting(false)
      }
      return
    }

    if (mode === 'register') {
      if (!email.trim()) {
        setErrorMsg('请输入有效的注册邮箱')
        return
      }
      if (!PASSWORD_RULE_RE.test(password)) {
        setErrorMsg('密码长度需为 8-72 位，且同时包含字母与数字')
        return
      }
      setSubmitting(true)
      try {
        const result = await registerClient({
          email: email.trim(),
          password,
          username: username.trim() || null,
          invite_code: inviteCode.trim() || null,
        })
        setSession(result)
        await appQueryClient.invalidateQueries({ queryKey: queryKeys.wallet() })
        toast.success('账号注册成功，已自动登录')
      } catch (err) {
        setErrorMsg(extractErrorMessage(err, '注册失败，请检查填写内容'))
      } finally {
        setSubmitting(false)
      }
      return
    }

    if (!currentPassword || !newPassword) {
      setErrorMsg('请输入当前密码与新密码')
      return
    }
    if (!PASSWORD_RULE_RE.test(newPassword)) {
      setErrorMsg('新密码长度需为 8-72 位，且同时包含字母与数字')
      return
    }
    if (newPassword !== confirmNewPassword) {
      setErrorMsg('两次输入的新密码不一致')
      return
    }
    setSubmitting(true)
    try {
      await changeClientPassword({
        current_password: currentPassword,
        new_password: newPassword,
      })
      clearSession()
      toast.success('密码修改成功，请使用新密码重新登录')
      setAuthModalMode('login')
    } catch (err) {
      setErrorMsg(extractErrorMessage(err, '修改密码失败，请核对当前密码'))
    } finally {
      setSubmitting(false)
    }
  }

  const meta = MODE_TITLES[mode]

  return (
    <AdaptiveSheet
      open={open}
      onOpenChange={(nextOpen) => {
        if (!nextOpen) closeAuthModal()
      }}
      title={meta.title}
      description={meta.subtitle}
      desktopVariant="modal"
      className="max-w-md"
    >
      <div className="flex flex-col gap-5">
        {mode !== 'change-password' ? (
          <div className="grid grid-cols-2 gap-1.5 rounded-xl border border-white/[0.08] bg-white/[0.03] p-1">
            <Button
              variant="subtle"
              size="sm"
              onClick={() => handleSwitchMode('login')}
              className={cn(
                'h-9 text-xs font-medium',
                mode === 'login' && 'bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
              )}
            >
              <LogIn className="h-3.5 w-3.5" aria-hidden="true" />
              密码登录
            </Button>
            <Button
              variant="subtle"
              size="sm"
              onClick={() => handleSwitchMode('register')}
              className={cn(
                'h-9 text-xs font-medium',
                mode === 'register' && 'bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
              )}
            >
              <UserPlus className="h-3.5 w-3.5" aria-hidden="true" />
              新用户注册
            </Button>
          </div>
        ) : null}

        <form onSubmit={handleSubmit} className="flex flex-col gap-4" noValidate>
          {mode !== 'change-password' ? (
            <>
              <div className="flex flex-col gap-1.5">
                <FieldLabel htmlFor="auth-email" required>
                  邮箱地址
                </FieldLabel>
                <Input
                  id="auth-email"
                  type="email"
                  autoComplete="email"
                  placeholder="name@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  disabled={submitting}
                />
              </div>

              {mode === 'register' ? (
                <div className="flex flex-col gap-1.5">
                  <FieldLabel htmlFor="auth-username" hint="可选，留空将自动生成">
                    展示昵称
                  </FieldLabel>
                  <Input
                    id="auth-username"
                    type="text"
                    autoComplete="nickname"
                    placeholder="给自己取一个笔名或称呼"
                    maxLength={64}
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    disabled={submitting}
                  />
                </div>
              ) : null}

              <div className="flex flex-col gap-1.5">
                <FieldLabel
                  htmlFor="auth-password"
                  required
                  hint={mode === 'register' ? '至少 8 位含字母与数字' : undefined}
                >
                  登录密码
                </FieldLabel>
                <Input
                  id="auth-password"
                  type="password"
                  autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                  placeholder="请输入登录密码"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  disabled={submitting}
                />
              </div>

              {mode === 'register' ? (
                <div className="flex flex-col gap-1.5">
                  <FieldLabel htmlFor="auth-invite" hint="可选">
                    好友邀请码
                  </FieldLabel>
                  <Input
                    id="auth-invite"
                    type="text"
                    placeholder="填入邀请码解锁额外星元奖励"
                    maxLength={32}
                    value={inviteCode}
                    onChange={(e) => setInviteCode(e.target.value)}
                    disabled={submitting}
                  />
                </div>
              ) : null}
            </>
          ) : (
            <>
              <div className="flex flex-col gap-1.5">
                <FieldLabel htmlFor="auth-current-pwd" required>
                  当前密码
                </FieldLabel>
                <Input
                  id="auth-current-pwd"
                  type="password"
                  autoComplete="current-password"
                  placeholder="请输入当前使用中的密码"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  disabled={submitting}
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <FieldLabel htmlFor="auth-new-pwd" required hint="至少 8 位含字母与数字">
                  新密码
                </FieldLabel>
                <Input
                  id="auth-new-pwd"
                  type="password"
                  autoComplete="new-password"
                  placeholder="请输入新密码"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  disabled={submitting}
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <FieldLabel htmlFor="auth-confirm-pwd" required>
                  确认新密码
                </FieldLabel>
                <Input
                  id="auth-confirm-pwd"
                  type="password"
                  autoComplete="new-password"
                  placeholder="再次输入新密码"
                  value={confirmNewPassword}
                  onChange={(e) => setConfirmNewPassword(e.target.value)}
                  disabled={submitting}
                />
              </div>
            </>
          )}

          {errorMsg ? (
            <p
              role="alert"
              className="m-0 rounded-xl border border-red-400/25 bg-[var(--naro-danger-soft)] px-3.5 py-2.5 text-xs text-red-200"
            >
              {errorMsg}
            </p>
          ) : null}

          <div className="flex flex-col gap-2 pt-1">
            <Button type="submit" variant="primary" size="lg" loading={submitting} className="w-full">
              {mode === 'login' ? (
                <>
                  <Sparkles className="h-4 w-4" aria-hidden="true" />
                  立即登录
                </>
              ) : mode === 'register' ? (
                <>
                  <UserPlus className="h-4 w-4" aria-hidden="true" />
                  创建账号并进入
                </>
              ) : (
                <>
                  <KeyRound className="h-4 w-4" aria-hidden="true" />
                  确认修改密码
                </>
              )}
            </Button>
          </div>
        </form>
      </div>
    </AdaptiveSheet>
  )
}
