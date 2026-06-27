import { useEffect, useState } from 'react'
import {
  Alert,
  Button,
  Card,
  Descriptions,
  Empty,
  Space,
  Spin,
  Table,
  Tabs,
  Tag,
  Typography,
} from 'antd'
import { ArrowLeftOutlined } from '@ant-design/icons'
import { ExperimentDetail as ExperimentDetailT, errMsg, expApi } from '../api/experiments-mvp'
import { fmt } from './Experiments'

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

interface Props {
  shortId: string
  onBack: () => void
}

export function ExperimentDetail({ shortId, onBack }: Props) {
  const [data, setData] = useState<ExperimentDetailT | null>(null)
  const [loading, setLoading] = useState(true)
  const [err, setErr] = useState('')

  useEffect(() => {
    setLoading(true)
    expApi
      .detail(shortId)
      .then(setData)
      .catch((e) => setErr(errMsg(e)))
      .finally(() => setLoading(false))
  }, [shortId])

  if (loading) return <Spin style={{ padding: 40 }} />
  if (err || !data)
    return (
      <Alert
        type="error"
        message={err || '实验不存在'}
        action={<Button onClick={onBack}>返回列表</Button>}
      />
    )

  return (
    <div>
      <Button
        icon={<ArrowLeftOutlined />}
        type="link"
        onClick={onBack}
        style={{ paddingLeft: 0 }}
      >
        返回实验列表
      </Button>
      <Typography.Title level={3} style={{ marginBottom: 4 }}>
        {data.name} <Tag color="blue">{data.short_id}</Tag>
      </Typography.Title>
      <Space style={{ marginBottom: 16 }}>
        <Tag color={STATUS_COLOR[data.status] || 'default'}>状态：{data.status}</Tag>
        <Tag color={JUDGE_COLOR[data.judgement] || 'default'}>判读：{data.judgement}</Tag>
        {data.is_standalone ? <Tag>独立实验</Tag> : <Tag color="purple">任务内实验</Tag>}
      </Space>

      <Tabs
        items={[
          { key: 'overview', label: '概览', children: <OverviewTab data={data} /> },
          { key: 'params', label: '参数资源', children: <ParamsTab data={data} /> },
          { key: 'runs', label: '运行过程', children: <RunsTab data={data} /> },
          { key: 'io', label: '输入输出', children: <IOTab data={data} /> },
          { key: 'assets', label: '数据资产', children: <AssetsTab data={data} /> },
          {
            key: 'judge',
            label: '判读',
            children: <JudgeTab data={data} />,
          },
          { key: 'provenance', label: '来源追溯', children: <ProvenanceTab /> },
          { key: 'tech', label: '技术信息', children: <TechTab data={data} /> },
        ]}
      />
    </div>
  )
}

function OverviewTab({ data }: { data: ExperimentDetailT }) {
  return (
    <Card size="small">
      <Descriptions column={2} bordered size="small">
        <Descriptions.Item label="实验短编号">{data.short_id}</Descriptions.Item>
        <Descriptions.Item label="实验名称">{data.name}</Descriptions.Item>
        <Descriptions.Item label="状态">
          <Tag color={STATUS_COLOR[data.status] || 'default'}>{data.status}</Tag>
        </Descriptions.Item>
        <Descriptions.Item label="判读">
          <Tag color={JUDGE_COLOR[data.judgement] || 'default'}>{data.judgement}</Tag>
        </Descriptions.Item>
        <Descriptions.Item label="实验类型">
          {data.is_standalone ? '独立实验' : '任务内实验'}
        </Descriptions.Item>
        <Descriptions.Item label="任务归属">
          {data.task || <Typography.Text type="secondary">—</Typography.Text>}
        </Descriptions.Item>
        <Descriptions.Item label="方案模板">{data.template_id || '—'}</Descriptions.Item>
        <Descriptions.Item label="方案版本">{data.template_version || '—'}</Descriptions.Item>
        <Descriptions.Item label="运行次数">{data.run_count}</Descriptions.Item>
        <Descriptions.Item label="最近运行">{data.latest_run_short_id || '—'}</Descriptions.Item>
        <Descriptions.Item label="创建时间">{fmt(data.created_at)}</Descriptions.Item>
        <Descriptions.Item label="更新时间">{fmt(data.updated_at)}</Descriptions.Item>
      </Descriptions>
    </Card>
  )
}

function ParamsTab({ data }: { data: ExperimentDetailT }) {
  const snap = data.parameter_snapshot as
    | { parameters?: Record<string, unknown>; data_inputs?: Record<string, string> }
    | null
  return (
    <Card size="small">
      <Descriptions column={1} bordered size="small">
        <Descriptions.Item label="代码 (code_ref)">{data.code_ref || '—'}</Descriptions.Item>
        <Descriptions.Item label="计算资源 (computer_ref)">
          {data.computer_ref || '—'}
        </Descriptions.Item>
        <Descriptions.Item label="队列">{data.queue || '—'}</Descriptions.Item>
      </Descriptions>
      <Typography.Title level={5} style={{ marginTop: 16 }}>
        参数快照
      </Typography.Title>
      {snap && snap.parameters ? (
        <pre style={{ background: '#fafafa', padding: 12, fontSize: 12, maxHeight: 320, overflow: 'auto' }}>
          {JSON.stringify(snap.parameters, null, 2)}
        </pre>
      ) : (
        <Empty description="未提交，暂无参数快照" />
      )}
      {snap && snap.data_inputs && Object.keys(snap.data_inputs).length > 0 && (
        <>
          <Typography.Title level={5}>数据输入端口</Typography.Title>
          <pre style={{ background: '#fafafa', padding: 12, fontSize: 12, maxHeight: 240, overflow: 'auto' }}>
            {JSON.stringify(snap.data_inputs, null, 2)}
          </pre>
        </>
      )}
    </Card>
  )
}

function RunsTab({ data }: { data: ExperimentDetailT }) {
  const runs = data.runs || []
  if (runs.length === 0) {
    return (
      <Card size="small">
        <Empty description="尚未提交运行" />
      </Card>
    )
  }
  return (
    <Card size="small" title="最近运行">
      <Table
        rowKey="short_id"
        size="small"
        pagination={false}
        dataSource={runs}
        columns={[
          {
            title: '运行短编号',
            dataIndex: 'short_id',
            render: (v: string) => <Tag color="blue">{v}</Tag>,
          },
        ]}
      />
      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
        MVP 仅暴露最近一次运行；历史运行请通过 AiiDA ProcessNode 关联查询。
      </Typography.Text>
    </Card>
  )
}

function IOTab({ data }: { data: ExperimentDetailT }) {
  const snap = data.parameter_snapshot as { data_inputs?: Record<string, string> } | null
  const inputs = snap?.data_inputs || {}
  const outputs = data.output_data_ids || []
  return (
    <Card size="small">
      <Typography.Title level={5}>输入数据</Typography.Title>
      {Object.keys(inputs).length > 0 ? (
        <Table
          rowKey="port"
          size="small"
          pagination={false}
          dataSource={Object.entries(inputs).map(([port, sid]) => ({ port, sid }))}
          columns={[
            { title: '端口', dataIndex: 'port' },
            {
              title: '数据短编号',
              dataIndex: 'sid',
              render: (v: string) => <Tag color="blue">{v}</Tag>,
            },
          ]}
        />
      ) : (
        <Empty description="无输入数据" />
      )}
      <Typography.Title level={5} style={{ marginTop: 16 }}>
        输出数据
      </Typography.Title>
      {outputs.length > 0 ? (
        <Table
          rowKey={(v, i) => `${v}-${i}`}
          size="small"
          pagination={false}
          dataSource={outputs.map((sid, i) => ({ sid, idx: i }))}
          columns={[
            {
              title: '数据短编号',
              dataIndex: 'sid',
              render: (v: string) => <Tag color="green">{v}</Tag>,
            },
          ]}
        />
      ) : (
        <Empty description="暂无输出数据" />
      )}
    </Card>
  )
}

function AssetsTab({ data }: { data: ExperimentDetailT }) {
  const outputs = data.output_data_ids || []
  return (
    <Card size="small" title={`输出数据资产（${outputs.length}）`}>
      {outputs.length > 0 ? (
        <Space wrap>
          {outputs.map((sid) => (
            <Tag color="green" key={sid}>
              {sid}
            </Tag>
          ))}
        </Space>
      ) : (
        <Empty description="暂无数据资产" />
      )}
    </Card>
  )
}

function JudgeTab({ data }: { data: ExperimentDetailT }) {
  // 注意：MVP 后端未单独提供 PATCH /judgement 端点；判读随提交或在批次监控中维护。
  return (
    <Card size="small">
      <Descriptions column={1} bordered size="small">
        <Descriptions.Item label="当前判读">
          <Tag color={JUDGE_COLOR[data.judgement] || 'default'}>{data.judgement}</Tag>
        </Descriptions.Item>
        <Descriptions.Item label="当前状态">
          <Tag color={STATUS_COLOR[data.status] || 'default'}>{data.status}</Tag>
        </Descriptions.Item>
      </Descriptions>
      <Alert
        type="info"
        showIcon
        style={{ marginTop: 16 }}
        message="判读与运行状态分离"
        description="实验的判读（可用/存疑/排除）与运行状态（已完成/需关注等）相互独立。当前 MVP 阶段判读在实验提交时初始化为“待判读”，并可在批次监控看板中聚合查看；后续将开放独立判读端点。"
      />
    </Card>
  )
}

function ProvenanceTab() {
  return (
    <Card size="small">
      <Empty description="来源追溯图（待接入 AiiDA Provenance 可视化）" />
    </Card>
  )
}

function TechTab({ data }: { data: ExperimentDetailT }) {
  return (
    <Card size="small">
      <Descriptions column={1} bordered size="small">
        <Descriptions.Item label="实验短编号">{data.short_id}</Descriptions.Item>
        <Descriptions.Item label="项目 ID">{data.project_id}</Descriptions.Item>
        <Descriptions.Item label="所有者 ID">{data.owner_id ?? '—'}</Descriptions.Item>
        <Descriptions.Item label="方案模板">{data.template_id || '—'}</Descriptions.Item>
        <Descriptions.Item label="实验类型标识">{data.experiment_type || '—'}</Descriptions.Item>
        <Descriptions.Item label="阶段 ID">{data.stage ?? '—'}</Descriptions.Item>
        <Descriptions.Item label="节点 ID">{data.node ?? '—'}</Descriptions.Item>
        <Descriptions.Item label="创建时间">{fmt(data.created_at)}</Descriptions.Item>
        <Descriptions.Item label="更新时间">{fmt(data.updated_at)}</Descriptions.Item>
      </Descriptions>
    </Card>
  )
}
