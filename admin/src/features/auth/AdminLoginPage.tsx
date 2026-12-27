import { App, Button, Card, Form, Input, Typography } from 'antd'
import { Lock, ShieldCheck, User } from 'lucide-react'
import { useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router'
import { loginAdmin } from '@/services/adminAuthApi'
import { extractErrorMessage } from '@/services/http'
import { useAdminAuthStore } from '@/stores/adminAuthStore'
import type { ApiSchema } from '@/types/api'

/**
 * 运营管理后台独立登录页（签发 `aud="spikeai:admin"` 隔离令牌，零硬编码口令）。
 */
export function AdminLoginPage() {
  const { message } = App.useApp()
  const navigate = useNavigate()
  const location = useLocation()
  const hydrated = useAdminAuthStore((s) => s.hydrated)
  const profile = useAdminAuthStore((s) => s.profile)
  const setLoginSession = useAdminAuthStore((s) => s.setLoginSession)
  const [submitting, setSubmitting] = useState(false)

  if (hydrated && profile) {
    return <Navigate to="/" replace />
  }

  const handleFinish = async (values: ApiSchema<'AdminLoginRequest'>) => {
    setSubmitting(true)
    try {
      const result = await loginAdmin({
        account: values.account.trim(),
        password: values.password,
      })
      setLoginSession(result)
      message.success(`欢迎进入运营台，${result.admin.display_name}`)
      const nextPath = (location.state as { from?: string } | null)?.from || '/'
      navigate(nextPath, { replace: true })
    } catch (err) {
      message.error(extractErrorMessage(err, '登录失败，请核对管理员账号或密码'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="flex min-h-dvh w-full items-center justify-center bg-[var(--sa-bg)] px-4 py-10">
      <Card className="w-full max-w-md border-[var(--sa-border)] bg-[var(--sa-surface)] shadow-xl">
        <div className="mb-6 flex flex-col items-center gap-2 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--sa-accent-soft)] text-[var(--sa-accent)]">
            <ShieldCheck className="h-6 w-6" aria-hidden="true" />
          </div>
          <Typography.Title level={4} className="m-0">
            SpikeAI 运营与治理管理台
          </Typography.Title>
          <Typography.Text type="secondary">请使用独立管理员账号登录（与 C 端用户身份物理隔离）</Typography.Text>
        </div>

        <Form<ApiSchema<'AdminLoginRequest'>>
          layout="vertical"
          onFinish={(values) => {
            void handleFinish(values)
          }}
          requiredMark="optional"
        >
          <Form.Item
            label="管理员账号或邮箱"
            name="account"
            rules={[{ required: true, message: '请输入管理员账号或邮箱' }]}
          >
            <Input
              size="large"
              prefix={<User className="h-4 w-4 text-[var(--sa-text-muted)]" aria-hidden="true" />}
              placeholder="例如 superadmin"
              disabled={submitting}
            />
          </Form.Item>

          <Form.Item label="登录密码" name="password" rules={[{ required: true, message: '请输入登录密码' }]}>
            <Input.Password
              size="large"
              prefix={<Lock className="h-4 w-4 text-[var(--sa-text-muted)]" aria-hidden="true" />}
              placeholder="请输入管理员密码"
              disabled={submitting}
            />
          </Form.Item>

          <Form.Item className="mb-0 pt-2">
            <Button type="primary" htmlType="submit" size="large" block loading={submitting}>
              安全登录管理台
            </Button>
          </Form.Item>
        </Form>
      </Card>
    </div>
  )
}
