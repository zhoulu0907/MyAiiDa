import { useEffect, useState } from 'react'
import { Button, Card, Form, Input, Modal, Table, Tag, Typography, message } from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import { useNavigate, useParams } from 'react-router-dom'
import { api, extractError } from '../api/client'
import type { ProjectSummary } from '../api/types'

export function Projects() {
  const { id } = useParams()
  const nav = useNavigate()
  const [items, setItems] = useState<ProjectSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [open, setOpen] = useState(false)
  const [form] = Form.useForm()

  const load = () => api.listProjects().then((r) => setItems(r.items)).finally(() => setLoading(false))

  useEffect(() => {
    load()
  }, [])

  async function create(values: { name: string; goal: string }) {
    try {
      await api.createProject(values.name, values.goal)
      message.success('项目已创建')
      setOpen(false)
      form.resetFields()
      load()
    } catch (e) {
      message.error(extractError(e))
    }
  }

  return (
    <div>
      <Typography.Title level={3}>项目</Typography.Title>
      <Button icon={<PlusOutlined />} type="primary" onClick={() => setOpen(true)} style={{ marginBottom: 16 }}>
        新建项目
      </Button>
      <Table
        rowKey="short_id"
        loading={loading}
        dataSource={items}
        onRow={(r) => ({ onClick: () => nav(`/projects/${r.short_id}`), style: { cursor: 'pointer' } })}
        columns={[
          { title: '名称', dataIndex: 'name' },
          { title: '短编号', dataIndex: 'short_id', render: (v) => <Tag color="blue">{v}</Tag> },
          { title: '目标', dataIndex: 'goal' },
          { title: '成员数', dataIndex: 'members' },
        ]}
      />
      <Modal title="新建项目" open={open} onCancel={() => setOpen(false)} onOk={() => form.submit()}>
        <Form form={form} layout="vertical" onFinish={create}>
          <Form.Item name="name" label="项目名称" rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          <Form.Item name="goal" label="研究目标">
            <Input.TextArea />
          </Form.Item>
        </Form>
      </Modal>
      {id && <Typography.Paragraph type="secondary">当前项目：{id}（驾驶舱详情见批次监控与数据资产）</Typography.Paragraph>}
    </div>
  )
}
