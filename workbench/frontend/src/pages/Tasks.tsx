import { useEffect, useState } from 'react'
import { Button, Form, Input, Modal, Select, Table, Tag, Typography, message } from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import { taskApi } from '../api/research-tasks'
import { api, extractError } from '../api/client'
import type { ProjectSummary } from '../api/types'
import type { TaskSummary } from '../api/research-tasks'
import { TaskDetail } from './TaskDetail'

const STATUS_COLOR: Record<string, string> = {
  草稿: 'default', 待执行: 'blue', 运行中: 'processing', 已完成: 'success', 异常: 'error',
}

const TEMPLATE_OPTIONS = [
  { value: 'relax_bands', label: '结构弛豫→能带计算' },
]

export function Tasks() {
  const [items, setItems] = useState<TaskSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [open, setOpen] = useState(false)
  const [projects, setProjects] = useState<ProjectSummary[]>([])
  const [selected, setSelected] = useState<string | null>(null)
  const [form] = Form.useForm()

  const load = () => {
    setLoading(true)
    taskApi.list().then((r) => setItems(r.items)).catch((e) => message.error(extractError(e))).finally(() => setLoading(false))
  }
  useEffect(() => { load() }, [])

  async function create(values: { name: string; project_short_id: string; objective?: string; task_type?: string; template_id?: string }) {
    try {
      const r = await taskApi.create(values)
      message.success(`任务已创建：${r.short_id}（${r.stages.length} 个阶段）`)
      setOpen(false); form.resetFields(); load()
    } catch (e) { message.error(extractError(e)) }
  }

  function openCreate() {
    if (projects.length === 0) {
      api.listProjects().then((r) => { setProjects(r.items); setOpen(true) }).catch((e) => message.error(extractError(e)))
    } else {
      setOpen(true)
    }
  }

  if (selected) return <TaskDetail shortId={selected} onBack={() => { setSelected(null); load() }} />

  return (
    <div>
      <Typography.Title level={3}>任务</Typography.Title>
      <Button icon={<PlusOutlined />} type="primary" onClick={openCreate} style={{ marginBottom: 16 }}>新建任务</Button>
      <Table
        rowKey="short_id" loading={loading} dataSource={items}
        onRow={(r) => ({ onClick: () => setSelected(r.short_id), style: { cursor: 'pointer' } })}
        columns={[
          { title: '名称', dataIndex: 'name' },
          { title: 'TSK', dataIndex: 'short_id', width: 120, render: (v) => <Tag color="blue">{v}</Tag> },
          { title: '项目', dataIndex: 'project', width: 80 },
          { title: '任务类型', dataIndex: 'task_type', width: 120, render: (v) => v || '-' },
          { title: '当前阶段', dataIndex: 'current_stage', width: 90, render: (v) => v ?? '-' },
          { title: '状态', dataIndex: 'status', width: 100, render: (v: string) => <Tag color={STATUS_COLOR[v] || 'default'}>{v}</Tag> },
          { title: '节点总数', dataIndex: 'node_count', width: 90 },
          { title: '已完成', dataIndex: 'completed_count', width: 80 },
          { title: '异常数', dataIndex: 'failed_count', width: 80 },
          { title: '创建人', dataIndex: 'owner', width: 100, render: (v) => v || '-' },
          { title: '创建时间', dataIndex: 'created_at', width: 160, render: (v) => new Date(v).toLocaleString() },
        ]}
      />
      <Modal title="新建任务" open={open} onCancel={() => setOpen(false)} onOk={() => form.submit()} width={560}>
        <Form form={form} layout="vertical" onFinish={create}>
          <Form.Item name="name" label="任务名称" rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          <Form.Item name="project_short_id" label="所属项目" rules={[{ required: true }]}>
            <Select placeholder="选择项目" options={projects.map((p) => ({ value: p.short_id, label: `${p.name}（${p.short_id}）` }))} />
          </Form.Item>
          <Form.Item name="task_type" label="任务类型">
            <Input placeholder="如：结构弛豫、能带计算" />
          </Form.Item>
          <Form.Item name="template_id" label="任务模板（可选）" tooltip="选择后将自动生成阶段与节点">
            <Select allowClear placeholder="不使用模板" options={TEMPLATE_OPTIONS} />
          </Form.Item>
          <Form.Item name="objective" label="研究目标">
            <Input.TextArea rows={2} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}
