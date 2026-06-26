import { Layout as AntLayout, Menu } from 'antd'
import { Routes, Route, Link, useLocation } from 'react-router-dom'
import type { ReactNode } from 'react'
import TaskTrace from './pages/TaskTrace'
import ExperimentDetail from './pages/ExperimentDetail'
import ProvenanceGraph from './pages/ProvenanceGraph'
import ArtifactDetail from './pages/ArtifactDetail'
import Reproducibility from './pages/Reproducibility'

const { Header, Sider, Content } = AntLayout

const menuItems = [
  { key: '/graph', label: <Link to="/graph">追溯图谱</Link> },
  { key: '/task/demo', label: <Link to="/task/demo">任务追溯</Link> },
  { key: '/experiment/demo', label: <Link to="/experiment/demo">实验详情</Link> },
  { key: '/artifact/demo', label: <Link to="/artifact/demo">数据产物</Link> },
  { key: '/reproducibility', label: <Link to="/reproducibility">复现包</Link> },
]

export function AppLayout({ children }: { children: ReactNode }) {
  const location = useLocation()
  const selected = menuItems.find((m) => location.pathname.startsWith(m.key.split('/').slice(0, 2).join('/')))
  return (
    <AntLayout style={{ minHeight: '100vh' }}>
      <Header style={{ color: '#fff', fontSize: 18 }}>科研流程追溯 Provenance</Header>
      <AntLayout>
        <Sider width={200} theme="light">
          <Menu mode="inline" defaultSelectedKeys={['/graph']} selectedKeys={[selected?.key ?? '/graph']} items={menuItems} style={{ height: '100%' }} />
        </Sider>
        <Content style={{ padding: 24 }}>{children}</Content>
      </AntLayout>
    </AntLayout>
  )
}

export default function App() {
  return (
    <AppLayout>
      <Routes>
        <Route path="/task/:taskId" element={<TaskTrace />} />
        <Route path="/experiment/:experimentId" element={<ExperimentDetail />} />
        <Route path="/graph" element={<ProvenanceGraph />} />
        <Route path="/artifact/:artifactId" element={<ArtifactDetail />} />
        <Route path="/reproducibility" element={<Reproducibility />} />
        <Route path="*" element={<ProvenanceGraph />} />
      </Routes>
    </AppLayout>
  )
}
