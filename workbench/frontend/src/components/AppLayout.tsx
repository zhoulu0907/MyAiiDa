import { Avatar, Dropdown, Layout, Menu, Space, Typography, Alert, Button } from 'antd'
import { LogoutOutlined, UserOutlined } from '@ant-design/icons'
import { useEffect, useState } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { api } from '../api/client'

const { Header, Sider, Content } = Layout

const menuItems = [
  { key: '/', label: '工作台' },
  { key: '/projects', label: '项目' },
  { key: '/templates', label: '方案库' },
  { key: '/data', label: '数据资产' },
  { key: '/datasets', label: '数据集' },
  { key: '/imports', label: '导入中心' },
  { key: '/compare', label: '结果对比' },
  { key: '/resources', label: '资源中心' },
  { key: '/exports/archive', label: '归档导出' },
  { key: '/imports/archive', label: '归档导入' },
]

export function AppLayout() {
  const nav = useNavigate()
  const loc = useLocation()
  const { user, logout } = useAuth()
  const [backendDown, setBackendDown] = useState(false)

  // GAP-P0-001-02：后端不可用 5s 内提示 + 重试（不显示空白页/堆栈）
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>
    const check = () => {
      api.runtimeStatus().then((s) => setBackendDown(!s || s.status === 'unreachable' || s.storage_ok === false)).catch(() => setBackendDown(true))
    }
    check()
    timer = setInterval(check, 5000)
    return () => clearInterval(timer)
  }, [])

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Header style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <Typography.Title level={4} style={{ color: '#fff', margin: 0 }}>
          量子通信科研数据管理台
        </Typography.Title>
        <Dropdown
          menu={{
            items: [
              {
                key: 'logout',
                label: '退出登录',
                icon: <LogoutOutlined />,
                onClick: () => {
                  logout()
                  nav('/login')
                },
              },
            ],
          }}
        >
          <Space style={{ color: '#fff', cursor: 'pointer' }}>
            <Avatar icon={<UserOutlined />} />
            {user?.display_name || user?.username}
          </Space>
        </Dropdown>
      </Header>
      <Layout>
        <Sider width={200} theme="light">
          <Menu
            mode="inline"
            selectedKeys={[loc.pathname]}
            defaultOpenKeys={['/']}
            items={menuItems}
            onClick={({ key }) => nav(key)}
            style={{ height: '100%' }}
          />
        </Sider>
        <Content style={{ padding: 24, background: '#f5f5f5' }}>
          {backendDown && (
            <Alert
              type="error"
              showIcon
              style={{ marginBottom: 16 }}
              message="后端服务不可用"
              description="无法连接业务后端，请确认后端已启动。将每 5 秒自动重试。"
              action={<Button size="small" onClick={() => window.location.reload()}>立即重试</Button>}
            />
          )}
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  )
}
