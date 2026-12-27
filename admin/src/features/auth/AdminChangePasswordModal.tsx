import { App, Form, Input, Modal } from 'antd'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { changeAdminPassword } from '@/services/adminAuthApi'
import { extractErrorMessage } from '@/services/http'
import { useAdminAuthStore } from '@/stores/adminAuthStore'

const PASSWORD_RULE_RE = /^(?=.*[A-Za-z])(?=.*\d).{8,72}$/

interface ChangePasswordFormValues {
  old_password: string
  new_password: string
  confirm_password: string
}

export interface AdminChangePasswordModalProps {
  open: boolean
  onClose: () => void
}

/** 管理员自主修改密码弹窗（成功后吊销旧令牌并引导重新登录）。 */
export function AdminChangePasswordModal({ open, onClose }: AdminChangePasswordModalProps) {
  const { message } = App.useApp()
  const navigate = useNavigate()
  const clearSession = useAdminAuthStore((s) => s.clearSession)
  const [form] = Form.useForm<ChangePasswordFormValues>()
  const [submitting, setSubmitting] = useState(false)

  const handleOk = async () => {
    const values = await form.validateFields()
    setSubmitting(true)
    try {
      await changeAdminPassword({
        old_password: values.old_password,
        new_password: values.new_password,
      })
      form.resetFields()
      onClose()
      clearSession()
      message.success('密码修改成功，请使用新密码重新登录')
      navigate('/login', { replace: true })
    } catch (err) {
      message.error(extractErrorMessage(err, '修改密码失败，请核对当前密码'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Modal
      open={open}
      title="修改管理员登录密码"
      confirmLoading={submitting}
      okText="确认修改"
      cancelText="取消"
      onCancel={() => {
        if (!submitting) {
          form.resetFields()
          onClose()
        }
      }}
      onOk={() => {
        void handleOk()
      }}
      destroyOnHidden
    >
      <Form<ChangePasswordFormValues> form={form} layout="vertical" className="pt-2">
        <Form.Item label="当前旧密码" name="old_password" rules={[{ required: true, message: '请输入当前旧密码' }]}>
          <Input.Password placeholder="请输入当前密码" />
        </Form.Item>
        <Form.Item
          label="新密码"
          name="new_password"
          rules={[
            { required: true, message: '请输入新密码' },
            { pattern: PASSWORD_RULE_RE, message: '长度需为 8-72 位且同时包含字母与数字' },
          ]}
        >
          <Input.Password placeholder="至少 8 位且包含字母与数字" />
        </Form.Item>
        <Form.Item
          label="确认新密码"
          name="confirm_password"
          dependencies={['new_password']}
          rules={[
            { required: true, message: '请再次输入新密码' },
            ({ getFieldValue }) => ({
              validator(_, value: string) {
                if (!value || getFieldValue('new_password') === value) {
                  return Promise.resolve()
                }
                return Promise.reject(new Error('两次输入的新密码不一致'))
              },
            }),
          ]}
        >
          <Input.Password placeholder="再次输入新密码" />
        </Form.Item>
      </Form>
    </Modal>
  )
}
