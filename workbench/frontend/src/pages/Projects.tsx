import { useEffect, useState } from 'react'
import { Alert, Button, Card, Col, Descriptions, Form, Input, Modal, Row, Spin, Statistic, Table, Tag, Timeline, Typography, message } from 'antd'
import { ArrowLeftOutlined, PlusOutlined } from '@ant-design/icons'
import { useNavigate, useParams } from 'react-router-dom'
import { api, extractError } from '../api/client'
import type { ProjectSummary } from '../api/types'

const STATUS_COLOR: Record<string, string> = {
  运行中: 'processing', 已完成: 'success', 需关注: 'warning', 已停止: 'default', 等待资源: 'blue', 草稿: 'default',
}
const JUDGE_COLOR: Record<string, string> = { 可用: 'success', 存疑: 'warning', 排除: 'error', 待判读: 'default' }

export function Projects() {
  const { id } = useParams()
  if (id) return <ProjectDashboard shortId={id} />
  return <ProjectList />
}

function ProjectList() {
  const nav = useNavigate()
  const [items, setItems] = useState<ProjectSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [open, setOpen] = useState(false)
  const [form] = Form.useForm()

  const load = () => api.listProjects().then((r) => setItems(r.items)).finally(() => setLoading(false))
  useEffect(() => { load() }, [])

  async function create(values: { name: string; goal: string }) {
    try {
      await api.createProject(values.name, values.goal)
      message.success('项目已创建'); setOpen(false); form.resetFields(); load()
    } catch (e) { message.error(extractError(e)) }
  }

  return (
    <div>
      <Typography.Title level={3}>项目</Typography.Title>
      <Button icon={<PlusOutlined />} type="primary" onClick={() => setOpen(true)} style={{ marginBottom: 16 }}>新建项目</Button>
      <Table
        rowKey="short_id" loading={loading} dataSource={items}
        onRow={(r) => ({ onClick: () => nav(`/projects/${r.short_id}`), style: { cursor: 'pointer' } })}
        columns={[
          { title: '名称', dataIndex: 'name' },
          { title: '短编号', dataIndex: 'short_id', render: (v) => <Tag color="blue">{v}</Tag> },
          { title: '目标', dataIndex: 'goal' },
          { title: '成员数', dataIndex: 'members' },
          { title: '操作', render: () => <a onClick={(e) => e.stopPropagation()}>查看驾驶舱 →</a> },
        ]}
      />
      <Modal title="新建项目" open={open} onCancel={() => setOpen(false)} onOk={() => form.submit()}>
        <Form form={form} layout="vertical" onFinish={create}>
          <Form.Item name="name" label="项目名称" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item name="goal" label="研究目标"><Input.TextArea /></Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

function ProjectDashboard({ shortId }: { shortId: string }) {
  const nav = useNavigate()
  const [data, setData] = useState<Awaited<ReturnType<typeof api.projectDashboard>> | null>(null)
  const [loading, setLoading] = useState(true)
  const [err, setErr] = useState('')

  useEffect(() => {
    api.projectDashboard(shortId).then(setData).catch((e) => setErr(extractError(e))).finally(() => setLoading(false))
  }, [shortId])

  if (loading) return <Spin style={{ padding: 40 }} />
  if (err || !data) return <Alert type="error" message={err || '项目不存在'} action={<Button onClick={() => nav('/projects')}>返回列表</Button>} />

  const totalRuns = data.runs.length

  return (
    <div>
      <Button icon={<ArrowLeftOutlined />} type="link" onClick={() => nav('/projects')} style={{ paddingLeft: 0 }}>返回项目列表</Button>
      <Typography.Title level={3}>
        {data.name} <Tag color="blue">{data.short_id}</Tag>
      </Typography.Title>
      <Descriptions column={3} bordered size="small" style={{ marginBottom: 16 }}>
        <Descriptions.Item label="研究目标" span={3}>{data.goal}</Descriptions.Item>
        <Descriptions.Item label="成员数">{data.members.length}</Descriptions.Item>
        <Descriptions.Item label="运行总数">{totalRuns}</Descriptions.Item>
        <Descriptions.Item label="数据集"><Button type="link" style={{ padding: 0 }} onClick={() => nav('/datasets')}>查看项目数据集 →</Button></Descriptions.Item>
      </Descriptions>

      <Row gutter={16} style={{ marginBottom: 16 }}>
        <Col span={12}>
          <Card title="运行状态分布" size="small">
            <Row>
              {Object.entries(data.status_counts).map(([k, v]) => (
                <Col span={8} key={k}><Statistic title={<Tag color={STATUS_COLOR[k] || 'default'}>{k}</Tag>} value={v} /></Col>
              ))}
              {Object.keys(data.status_counts).length === 0 && <Col><Typography.Text type="secondary">暂无运行</Typography.Text></Col>}
            </Row>
          </Card>
        </Col>
        <Col span={12}>
          <Card title="结果判读看板（点击数字跳转）" size="small">
            <Row>
              {(['待判读', '可用', '存疑', '排除'] as const).map((k) => (
                <Col span={6} key={k}>
                  <div style={{ cursor: 'pointer', textAlign: 'center' }} onClick={() => nav(`/data?judgement=${k}`)}>
                    <Tag color={JUDGE_COLOR[k]}>{k}</Tag>
                    <div style={{ fontSize: 22, fontWeight: 600 }}>{data.judgement_board[k] || 0}</div>
                  </div>
                </Col>
              ))}
            </Row>
          </Card>
        </Col>
      </Row>

      <Card title={`项目运行（${totalRuns}）— 点击进入运行详情`} style={{ marginBottom: 16 }}>
        <Table
          rowKey="short_id" size="small" pagination={{ pageSize: 10 }}
          dataSource={data.runs}
          onRow={(r) => ({ onClick: () => nav(`/runs/${r.short_id}`), style: { cursor: 'pointer' } })}
          columns={[
            { title: '名称', dataIndex: 'name' },
            { title: '短编号', dataIndex: 'short_id', render: (v) => <Tag color="blue">{v}</Tag> },
            { title: '状态', dataIndex: 'status', render: (v: string) => <Tag color={STATUS_COLOR[v] || 'default'}>{v}</Tag> },
            { title: '判读', dataIndex: 'judgement', render: (v: string) => <Tag color={JUDGE_COLOR[v] || 'default'}>{v}</Tag> },
          ]}
        />
      </Card>

      <Card title="近期活动">
        {data.activity && data.activity.length > 0 ? (
          <Timeline items={data.activity.map((a, i) => ({ key: i, children: <span><strong>{a.actor}</strong> · {a.action} · <Typography.Text type="secondary">{new Date(a.at).toLocaleString()}</Typography.Text>{a.reason ? `（${a.reason}）` : ''}</span> }))} />
        ) : <Typography.Text type="secondary">暂无活动</Typography.Text>}
      </Card>
    </div>
  )
}
