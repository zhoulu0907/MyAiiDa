import { Avatar, Dropdown, Layout, Menu, Space, Typography } from 'antd'
import { LogoutOutlined, UserOutlined } from '@ant-design/icons'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'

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

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Header style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <Typography.Title level={4} style={{ color: '#fff', margin: 0 }}>
          AiiDA 实验室科研工作台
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
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  )
}
