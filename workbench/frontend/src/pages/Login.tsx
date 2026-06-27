import { LockOutlined, UserOutlined } from '@ant-design/icons'
import { Button, Card, Form, Input, Typography, message } from 'antd'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { extractError } from '../api/client'

export function Login() {
  const nav = useNavigate()
  const [params] = useSearchParams()
  const { login } = useAuth()

  async function onFinish(values: { username: string; password: string }) {
    try {
      await login(values.username, values.password)
      const redirect = params.get('redirect')
      nav(redirect && redirect.startsWith('/') ? redirect : '/')
    } catch (e) {
      message.error(extractError(e))
    }
  }

  return (
    <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '100vh', background: '#f0f2f5' }}>
      <Card style={{ width: 380 }}>
        <Typography.Title level={3} style={{ textAlign: 'center', marginBottom: 24 }}>
          量子通信科研数据管理台
        </Typography.Title>
        <Form onFinish={onFinish} initialValues={{ username: 'researcher1', password: 'pw-researcher1' }}>
          <Form.Item name="username" rules={[{ required: true, message: '请输入用户名' }]}>
            <Input prefix={<UserOutlined />} placeholder="用户名" />
          </Form.Item>
          <Form.Item name="password" rules={[{ required: true, message: '请输入密码' }]}>
            <Input.Password prefix={<LockOutlined />} placeholder="密码" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block>
            登录
          </Button>
        </Form>
      </Card>
    </div>
  )
}
