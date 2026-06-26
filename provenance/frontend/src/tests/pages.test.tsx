import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, expect, test, vi } from 'vitest'

const mockApi = vi.hoisted(() => ({
  taskGraph: vi.fn(),
  upstream: vi.fn(),
  downstream: vi.fn(),
  artifact: vi.fn(),
  experiment: vi.fn(),
  stateAffected: vi.fn(),
  reproducibility: vi.fn(),
  postEvent: vi.fn(),
}))
vi.mock('../api/client', () => ({ ProvenanceAPI: mockApi }))

import TaskTrace from '../pages/TaskTrace'
import ArtifactDetail from '../pages/ArtifactDetail'
import Reproducibility from '../pages/Reproducibility'

beforeEach(() => {
  Object.values(mockApi).forEach((fn) => fn.mockReset())
})

// TC-UI-001 任务追溯页渲染任务信息与失败节点
test('TaskTrace renders task info and failed nodes', async () => {
  mockApi.taskGraph.mockResolvedValue({
    nodes: [
      { id: 't1', node_type: 'task', task_name: '标定任务A', status: 'running' },
      { id: 'n1', node_type: 'node', status: 'failed', error_message: 'timeout' },
      { id: 'a1', node_type: 'artifact', artifact_name: 'out.csv', artifact_type: 'processed_data', version: '1' },
    ],
    edges: [],
  })
  render(
    <MemoryRouter initialEntries={['/task/t1']}>
      <Routes>
        <Route path="/task/:taskId" element={<TaskTrace />} />
      </Routes>
    </MemoryRouter>,
  )
  await waitFor(() => expect(screen.getByText(/标定任务A/)).toBeInTheDocument())
  expect(screen.getByText('异常节点 (1)')).toBeInTheDocument()
  expect(screen.getByText('timeout')).toBeInTheDocument()
})

// TC-UI-008 数据产物详情页渲染
test('ArtifactDetail renders artifact fields', async () => {
  mockApi.artifact.mockResolvedValue({ artifact_id: 'a1', artifact_name: '光谱.csv', artifact_type: 'raw_data', quality_status: 'valid' })
  mockApi.upstream.mockResolvedValue({ nodes: [], edges: [] })
  mockApi.downstream.mockResolvedValue({ nodes: [], edges: [] })
  render(
    <MemoryRouter initialEntries={['/artifact/a1']}>
      <Routes>
        <Route path="/artifact/:artifactId" element={<ArtifactDetail />} />
      </Routes>
    </MemoryRouter>,
  )
  await waitFor(() => expect(screen.getByText('光谱.csv')).toBeInTheDocument())
})

// TC-UI-009 复现包生成（大文件引用提示 TC-UI-010）
test('Reproducibility generates package with reference note', async () => {
  mockApi.reproducibility.mockResolvedValue({
    meta: { target_type: 'task', target_id: 't1', generated_at: '2026-06-26T10:00:00Z' },
    note: '大文件仅保存引用，不内联内容',
    graph: { nodes: [], edges: [] },
  })
  render(
    <MemoryRouter>
      <Reproducibility />
    </MemoryRouter>,
  )
  fireEvent.change(screen.getByPlaceholderText('例如 t'), { target: { value: 't1' } })
  fireEvent.click(screen.getByRole('button', { name: /生成复现包/ }))
  await waitFor(() => expect(screen.getByText(/大文件仅保存引用/)).toBeInTheDocument())
  expect(mockApi.reproducibility).toHaveBeenCalledWith(
    expect.objectContaining({ target_id: 't1', format: 'json' }),
  )
})
