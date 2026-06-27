import { Navigate, Route, Routes } from 'react-router-dom'
import { Spin } from 'antd'
import { useAuth } from './auth/AuthContext'
import { AppLayout } from './components/AppLayout'
import { Login } from './pages/Login'
import { Workbench } from './pages/Workbench'
import { Projects } from './pages/Projects'
import { Templates } from './pages/Templates'
import { Designer } from './pages/Designer'
import { BatchMonitor } from './pages/BatchMonitor'
import { RunDetailPage } from './pages/RunDetail'
import { DataCatalog } from './pages/DataCatalog'
import { DataDetail } from './pages/DataDetail'
import { ImportCenter } from './pages/ImportCenter'
import { Compare } from './pages/Compare'
import { Datasets } from './pages/Datasets'
import { Resources } from './pages/Resources'
import { ArchiveExport } from './pages/ArchiveExport'
import { ArchiveImport } from './pages/ArchiveImport'
import { Experiments } from './pages/Experiments'
import { Tasks } from './pages/Tasks'
import { TaskDesigner } from './pages/TaskDesigner'
import { DataSearch } from './pages/DataSearch'

function Protected({ children }: { children: JSX.Element }) {
  const { user, loading } = useAuth()
  if (loading) return <Spin style={{ padding: 80 }} />
  if (!user) return <Navigate to="/login" replace />
  return children
}

export default function App() {
  const { user } = useAuth()
  return (
    <Routes>
      <Route path="/login" element={user ? <Navigate to="/" replace /> : <Login />} />
      <Route
        path="/"
        element={
          <Protected>
            <AppLayout />
          </Protected>
        }
      >
        <Route index element={<Workbench />} />
        <Route path="workbench" element={<Workbench />} />
        <Route path="experiments" element={<Experiments />} />
        <Route path="tasks" element={<Tasks />} />
        <Route path="tasks/:taskId/designer" element={<TaskDesigner />} />
        <Route path="projects" element={<Projects />} />
        <Route path="projects/:id" element={<Projects />} />
        <Route path="templates" element={<Templates />} />
        <Route path="experiments/new" element={<Designer />} />
        <Route path="experiments/:batchId" element={<BatchMonitor />} />
        <Route path="runs/:runId" element={<RunDetailPage />} />
        <Route path="data" element={<DataCatalog />} />
        <Route path="data/search" element={<DataSearch />} />
        <Route path="data/:assetId" element={<DataDetail />} />
        <Route path="datasets" element={<Datasets />} />
        <Route path="imports" element={<ImportCenter />} />
        <Route path="compare" element={<Compare />} />
        <Route path="resources" element={<Resources />} />
        <Route path="exports/archive" element={<ArchiveExport />} />
        <Route path="imports/archive" element={<ArchiveImport />} />
      </Route>
    </Routes>
  )
}
