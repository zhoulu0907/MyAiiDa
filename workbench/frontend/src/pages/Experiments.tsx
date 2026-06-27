import { useEffect, useMemo, useState } from 'react'
import {
  Alert,
  Button,
  Card,
  Form,
  Input,
  Modal,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  message,
} from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  ExperimentBrief,
  errMsg,
  expApi,
  listProjects,
} from '../api/experiments-mvp'
import { ExperimentDetail } from './ExperimentDetail'

const STATUS_COLOR: Record<string, string> = {
  草稿: 'default',
  等待资源: 'blue',
  运行中: 'processing',
  已完成: 'success',
  需关注: 'warning',
  已停止: 'default',
}
const JUDGE_COLOR: Record<string, string> = {
  待判读: 'default',
  可用: 'success',
  存疑: 'warning',
  排除: 'error',
}

export function Experiments() {
  const [params, setParams] = useSearchParams()
  const detailId = params.get('detail')
  if (detailId) {
    return (
      <ExperimentDetailWrapper
        shortId={detailId}
        onBack={() => {
          params.delete('detail')
          setParams(params, { replace: true })
        }}
      />
    )
  }
  return <ExperimentList />
}

function ExperimentDetailWrapper({ shortId, onBack }: { shortId: string; onBack: () => void }) {
  // 通过 key 重置内部状态，保证切换实验时重新加载
  return <ExperimentDetail key={shortId} shortId={shortId} onBack={onBack} />
}

function ExperimentList() {
  const nav = useNavigate()
  const [items, setItems] = useState<ExperimentBrief[]>([])
  const [projects, setProjects] = useState<Array<{ short_id: string; name: string }>>([])
  const [loading, setLoading] = useState(true)
  const [err, setErr] = useState('')
  const [open, setOpen] = useState(false)
  const [form] = Form.useForm()

  const [fProject, setFProject] = useState<string | undefined>(undefined)
  const [fStandalone, setFStandalone] = useState<string | undefined>(undefined)
  const [fStatus, setFStatus] = useState<string | undefined>(undefined)

  const loadProjects = () =>
    listProjects()
      .then((r) => setProjects(r.items))
      .catch(() => {
        /* 项目列表加载失败不阻塞实验列表 */
      })

  const load = () => {
    setLoading(true)
    const params: Record<string, string> = {}
    if (fProject) params.project = fProject
    if (fStandalone === 'true') params.standalone = 'true'
    if (fStandalone === 'false') params.standalone = 'false'
    if (fStatus) params.status_filter = fStatus
    expApi
      .list(params)
      .then((r) => setItems(r.items))
      .catch((e) => setErr(errMsg(e)))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    loadProjects()
  }, [])
  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fProject, fStandalone, fStatus])

  async function create(values: {
    name: string
    project_short_id: string
    template_id?: string
    is_standalone?: boolean
  }) {
    try {
      const data = await expApi.create({
        name: values.name,
        project_short_id: values.project_short_id,
        template_id: values.template_id || '',
        is_standalone: values.is_standalone ?? true,
      })
      message.success('实验草稿已创建')
      setOpen(false)
      form.resetFields()
      // 直接进入详情
      nav(`/experiments?detail=${data.short_id}`)
    } catch (e) {
      message.error(errMsg(e))
    }
  }

  const columns = useMemo(
    () => [
      { title: '名称', dataIndex: 'name', ellipsis: true },
      {
        title: 'EXP',
        dataIndex: 'short_id',
        width: 110,
        render: (v: string) => <Tag color="blue">{v}</Tag>,
      },
      {
        title: '项目',
        dataIndex: 'project_id',
        width: 90,
        render: (v: number) => {
          const p = projects.find((x) => x.short_id === `PRJ${String(v).padStart(3, '0')}`)
          return p ? p.name : `#${v}`
        },
      },
      {
        title: '任务',
        dataIndex: 'task',
        width: 110,
        render: (v: string) => v || <Typography.Text type="secondary">—</Typography.Text>,
      },
      {
        title: '类型',
        dataIndex: 'is_standalone',
        width: 90,
        render: (v: boolean) => (v ? '独立实验' : '任务内'),
      },
      {
        title: '状态',
        dataIndex: 'status',
        width: 100,
        render: (v: string) => <Tag color={STATUS_COLOR[v] || 'default'}>{v}</Tag>,
      },
      {
        title: '判读',
        dataIndex: 'judgement',
        width: 90,
        render: (v: string) => <Tag color={JUDGE_COLOR[v] || 'default'}>{v}</Tag>,
      },
      { title: '运行次数', dataIndex: 'run_count', width: 90 },
      { title: '创建时间', dataIndex: 'created_at', width: 170, render: (v: string) => fmt(v) },
    ],
    [projects],
  )

  return (
    <div>
      <Space style={{ marginBottom: 16, width: '100%', justifyContent: 'space-between' }}>
        <Typography.Title level={3} style={{ margin: 0 }}>
          实验
        </Typography.Title>
        <Button icon={<PlusOutlined />} type="primary" onClick={() => setOpen(true)}>
          新建实验
        </Button>
      </Space>

      <Card size="small" style={{ marginBottom: 16 }}>
        <Space wrap>
          <Select
            allowClear
            placeholder="筛选项目"
            style={{ width: 200 }}
            value={fProject}
            onChange={(v) => setFProject(v)}
            options={projects.map((p) => ({ label: `${p.name} (${p.short_id})`, value: p.short_id }))}
          />
          <Select
            allowClear
            placeholder="独立/任务内"
            style={{ width: 140 }}
            value={fStandalone}
            onChange={(v) => setFStandalone(v)}
            options={[
              { label: '独立实验', value: 'true' },
              { label: '任务内', value: 'false' },
            ]}
          />
          <Select
            allowClear
            placeholder="状态"
            style={{ width: 140 }}
            value={fStatus}
            onChange={(v) => setFStatus(v)}
            options={[
              { label: '草稿', value: '草稿' },
              { label: '等待资源', value: '等待资源' },
              { label: '运行中', value: '运行中' },
              { label: '已完成', value: '已完成' },
              { label: '需关注', value: '需关注' },
              { label: '已停止', value: '已停止' },
            ]}
          />
        </Space>
      </Card>

      {err && <Alert type="error" message={err} style={{ marginBottom: 16 }} />}

      <Table
        rowKey="short_id"
        loading={loading}
        dataSource={items}
        columns={columns}
        pagination={{ pageSize: 15 }}
        onRow={(r) => ({
          onClick: () => nav(`/experiments?detail=${r.short_id}`),
          style: { cursor: 'pointer' },
        })}
      />

      <Modal
        title="新建实验"
        open={open}
        onCancel={() => setOpen(false)}
        onOk={() => form.submit()}
        destroyOnClose
      >
        <Form
          form={form}
          layout="vertical"
          onFinish={create}
          initialValues={{ is_standalone: true }}
        >
          <Form.Item name="name" label="实验名称" rules={[{ required: true }]}>
            <Input placeholder="如：Si 带结构计算" />
          </Form.Item>
          <Form.Item name="project_short_id" label="所属项目" rules={[{ required: true }]}>
            <Select
              placeholder="选择项目"
              options={projects.map((p) => ({ label: `${p.name} (${p.short_id})`, value: p.short_id }))}
            />
          </Form.Item>
          <Form.Item name="template_id" label="方案模板">
            <Input placeholder="留空表示暂不绑定方案" />
          </Form.Item>
          <Form.Item name="is_standalone" label="实验类型">
            <Select
              options={[
                { label: '独立实验', value: true },
                { label: '任务内实验', value: false },
              ]}
            />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

function fmt(v?: string): string {
  if (!v) return '—'
  try {
    return new Date(v).toLocaleString()
  } catch {
    return v
  }
}

export { fmt }
