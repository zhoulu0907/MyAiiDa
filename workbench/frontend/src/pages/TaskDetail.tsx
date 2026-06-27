import { useEffect, useMemo, useRef, useState } from 'react'
import { Alert, Button, Card, Descriptions, Input, Modal, Progress, Space, Spin, Table, Tabs, Tag, Timeline, Typography, message } from 'antd'
import { ArrowLeftOutlined, CheckCircleOutlined, ExperimentOutlined, PlayCircleOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { Graph } from '@antv/g6'
import { taskApi } from '../api/research-tasks'
import { extractError } from '../api/client'
import type { TaskDetail as TaskDetailT, GraphNodeData, ReplayEvent, TaskGraphData, TaskResults, ValidationResult } from '../api/research-tasks'

const STATUS_COLOR: Record<string, string> = {
  草稿: 'default', 待执行: 'blue', 运行中: 'processing', 已完成: 'success', 异常: 'error', 人工确认中: 'warning', 未开始: 'default',
}

const EVENT_COLOR: Record<string, string> = {
  'task.started': 'green',
  'stage.entered': 'blue',
  'stage.completed': 'gray',
  'node.state_change': 'blue',
  'task.completed': 'gold',
}

const AVAILABLE_STATUS = new Set(['已完成', 'processed', 'finished', 'success', 'available', '已处理'])

// G6 节点配色：task=蓝, stage=青, experiment=绿, run=橙, data=灰紫
const TYPE_COLOR: Record<string, { fill: string; stroke: string }> = {
  task: { fill: '#1677ff', stroke: '#0958d9' },
  stage: { fill: '#13c2c2', stroke: '#08979c' },
  experiment: { fill: '#52c41a', stroke: '#389e0d' },
  run: { fill: '#fa8c16', stroke: '#d46b08' },
  data: { fill: '#722ed1', stroke: '#531dab' },
}
const DEFAULT_NODE_COLOR = { fill: '#8c8c8c', stroke: '#595959' }

interface DataAssetRow {
  dat: string
  nodeShortId: string
  nodeName: string
  expShortId?: string
  status: string
}

function eventText(e: ReplayEvent): string {
  switch (e.event) {
    case 'task.started': return `任务创建：${e.name}（${e.short_id}）`
    case 'stage.entered': return `进入阶段：${e.name}（第 ${Number(e.order) + 1} 阶段）`
    case 'stage.completed': return `阶段 ${e.short_id} 完成，状态：${e.status}`
    case 'node.state_change':
      return `节点 ${e.name}（${e.short_id}）状态变更：${e.from} → ${e.to}`
    case 'task.completed': return `任务 ${e.short_id} 结束，状态：${e.status}`
    default: return '过程事件'
  }
}

export function TaskDetail({ shortId, onBack }: { shortId: string; onBack: () => void }) {
  const nav = useNavigate()
  const [detail, setDetail] = useState<TaskDetailT | null>(null)
  const [replay, setReplay] = useState<{ events: ReplayEvent[] } | null>(null)
  const [loading, setLoading] = useState(true)
  const [err, setErr] = useState('')
  const [validating, setValidating] = useState(false)
  const [starting, setStarting] = useState(false)
  const [bindNode, setBindNode] = useState<string | null>(null)
  const [bindExpId, setBindExpId] = useState('')
  // 预加载结果，用于节点→实验短编号映射（详情接口的 node 仅含 experiment_id 数字）
  const [results, setResults] = useState<TaskResults | null>(null)
  const [graphData, setGraphData] = useState<TaskGraphData | null>(null)
  const graphRef = useRef<HTMLDivElement>(null)
  const expShortByNode: Record<string, string> = {}
  results?.node_results.forEach((r) => { if (r.experiment_short_id) expShortByNode[r.node_short_id] = r.experiment_short_id })

  const dataAssets = useMemo<DataAssetRow[]>(() => {
    if (!results) return []
    const seen = new Set<string>()
    const rows: DataAssetRow[] = []
    const push = (dat: string, node: { short_id: string; name: string } | null, expShortId: string | undefined, status: string) => {
      if (!dat || seen.has(dat)) return
      seen.add(dat)
      rows.push({ dat, nodeShortId: node?.short_id ?? '', nodeName: node?.name ?? '', expShortId, status })
    }
    results.result_data_ids.forEach((dat) => push(dat, null, undefined, results.status))
    results.node_results.forEach((r) => {
      const ids = (r.experiment_output_data_ids && r.experiment_output_data_ids.length ? r.experiment_output_data_ids : r.output_data_ids) || []
      ids.forEach((dat) => push(dat, { short_id: r.node_short_id, name: r.name }, r.experiment_short_id, r.experiment_status || r.status))
    })
    return rows
  }, [results])
  const availableCount = dataAssets.filter((r) => AVAILABLE_STATUS.has(r.status)).length

  const loadDetail = () => {
    setLoading(true); setErr('')
    taskApi.detail(shortId)
      .then((d) => setDetail(d))
      .catch((e) => setErr(extractError(e)))
      .finally(() => setLoading(false))
  }
  useEffect(() => {
    loadDetail()
    taskApi.results(shortId)
      .then(setResults)
      .catch((e) => { message.error(extractError(e)); setResults({ short_id: shortId, status: '', result_data_ids: [], node_results: [] }) })
    taskApi.replay(shortId)
      .then(setReplay)
      .catch((e) => { message.error(extractError(e)); setReplay({ events: [] }) })
    taskApi.graphData(shortId)
      .then(setGraphData)
      .catch(() => setGraphData(null))
  }, [shortId])

  // 渲染 AiiDA provenance 知识图谱（任务→阶段→节点→实验→运行→数据）
  useEffect(() => {
    if (!graphData || graphData.nodes.length === 0 || !graphRef.current) return
    const container = graphRef.current
    const graph = new Graph({
      container,
      width: container.clientWidth || 800,
      height: 500,
      autoFit: 'view',
      padding: 30,
      data: {
        nodes: graphData.nodes.map((n: GraphNodeData) => ({ id: n.id, data: { type: n.type, label: n.label } })),
        edges: graphData.edges.map((e) => ({ source: e.source, target: e.target, data: { label: e.label } })),
      },
      layout: { type: 'dagre', rankdir: 'LR', nodesep: 30, ranksep: 60 },
      node: {
        type: 'rect',
        style: (d) => {
          const t = String(d.data?.type ?? '')
          const c = TYPE_COLOR[t] || DEFAULT_NODE_COLOR
          // label 含 \n，G6 默认不换行，取第一段保证可读
          const labelText = String(d.data?.label ?? '').split('\n')[0]
          return {
            size: [120, 40],
            radius: 8,
            fill: c.fill,
            stroke: c.stroke,
            lineWidth: 1,
            labelText,
            labelFontSize: 11,
            labelFill: '#fff',
            labelPlacement: 'center',
          }
        },
      },
      edge: {
        type: 'line',
        style: (d) => ({
          endArrow: true,
          stroke: '#bfbfbf',
          labelText: String(d.data?.label ?? ''),
          labelFontSize: 10,
          labelFill: '#595959',
        }),
      },
      behaviors: ['drag-canvas', 'zoom-canvas', 'drag-element'],
    })
    graph.render()
    return () => {
      graph.destroy()
    }
  }, [graphData])

  function runValidate() {
    setValidating(true)
    taskApi.validate(shortId)
      .then((r: ValidationResult) => {
        if (r.valid) message.success('校验通过')
        else Modal.warning({ title: '校验未通过', content: r.errors.map((x) => <div key={x}>{x}</div>) })
      })
      .catch((e) => message.error(extractError(e)))
      .finally(() => setValidating(false))
  }

  function runStart() {
    setStarting(true)
    taskApi.start(shortId)
      .then((r) => {
        message.success(`任务已启动，状态：${r.status}`)
        loadDetail()
      })
      .catch((e) => message.error(extractError(e)))
      .finally(() => setStarting(false))
  }

  function doBind() {
    if (!bindNode || !bindExpId.trim()) return
    taskApi.bindExperiment(shortId, bindNode, bindExpId.trim())
      .then(() => {
        message.success('实验已绑定'); setBindNode(null); setBindExpId('')
        loadDetail()
        taskApi.results(shortId).then(setResults).catch(() => {})
      })
      .catch((e) => message.error(extractError(e)))
  }

  if (loading) return <Spin style={{ padding: 40 }} />
  if (err || !detail) return <Alert type="error" message={err || '任务不存在'} action={<Button onClick={onBack}>返回</Button>} />

  const progress = detail.node_count > 0 ? Math.round((detail.completed_count / detail.node_count) * 100) : 0
  const canStart = detail.status === '草稿' || detail.status === '待执行'

  return (
    <div>
      <Button icon={<ArrowLeftOutlined />} type="link" onClick={onBack} style={{ paddingLeft: 0 }}>返回任务列表</Button>
      <Space style={{ marginBottom: 16 }}>
        <Typography.Title level={3} style={{ margin: 0 }}>
          {detail.name} <Tag color="blue">{detail.short_id}</Tag>
        </Typography.Title>
        <Space>
          <Button icon={<CheckCircleOutlined />} onClick={runValidate} loading={validating}>校验</Button>
          <Button type="primary" icon={<PlayCircleOutlined />} onClick={runStart} loading={starting} disabled={!canStart}>启动</Button>
        </Space>
      </Space>

      <Tabs
        defaultActiveKey="overview"
        items={[
          {
            key: 'overview',
            label: '概览',
            children: (
              <Space direction="vertical" style={{ width: '100%' }}>
                <Card size="small">
                  <Descriptions column={2} bordered size="small">
                    <Descriptions.Item label="任务类型">{detail.task_type || '-'}</Descriptions.Item>
                    <Descriptions.Item label="状态"><Tag color={STATUS_COLOR[detail.status] || 'default'}>{detail.status}</Tag></Descriptions.Item>
                    <Descriptions.Item label="模板">{detail.template_id || '-'}</Descriptions.Item>
                    <Descriptions.Item label="创建人">{detail.owner || '-'}</Descriptions.Item>
                    <Descriptions.Item label="创建时间">{new Date(detail.created_at).toLocaleString()}</Descriptions.Item>
                    <Descriptions.Item label="目标" span={2}>{detail.objective || '-'}</Descriptions.Item>
                  </Descriptions>
                </Card>
                <Card size="small" title="进度">
                  <Progress percent={progress} status={detail.failed_count > 0 ? 'exception' : detail.status === '已完成' ? 'success' : 'active'} />
                  <Space>
                    <Tag>节点 {detail.node_count}</Tag>
                    <Tag color="success">已完成 {detail.completed_count}</Tag>
                    <Tag color="error">异常 {detail.failed_count}</Tag>
                  </Space>
                </Card>
                <Card size="small" title="Provenance 知识图谱" styles={{ body: { padding: 0 } }}
                  extra={<Button size="small" onClick={() => nav(`/tasks/${shortId}/designer`)}>编辑画布</Button>}>
                  {!graphData ? (
                    <Spin style={{ display: 'block', padding: 40 }} />
                  ) : graphData.nodes.length === 0 ? (
                    <Typography.Text type="secondary" style={{ display: 'block', padding: 24 }}>暂无图谱数据</Typography.Text>
                  ) : (
                    <div ref={graphRef} style={{ width: '100%', height: 500 }} />
                  )}
                </Card>
              </Space>
            ),
          },
          {
            key: 'nodes',
            label: '阶段节点',
            children: detail.stages.length === 0 ? (
              <Typography.Text type="secondary">暂无阶段节点</Typography.Text>
            ) : (
              <Space direction="vertical" style={{ width: '100%' }}>
                {detail.stages.map((stg) => (
                  <Card
                    key={stg.short_id}
                    size="small"
                    title={<Space>第 {stg.order + 1} 阶段：{stg.name} <Tag color={STATUS_COLOR[stg.status] || 'default'}>{stg.status}</Tag></Space>}
                  >
                    <Table
                      rowKey="short_id" size="small" pagination={false}
                      dataSource={stg.nodes}
                      columns={[
                        { title: '节点', dataIndex: 'short_id', width: 110, render: (v) => <Tag color="purple">{v}</Tag> },
                        { title: '名称', dataIndex: 'name' },
                        { title: '类型', dataIndex: 'node_type', width: 100 },
                        {
                          title: '状态', dataIndex: 'status', width: 110,
                          render: (v: string) => <Tag color={STATUS_COLOR[v] || 'default'}>{v}</Tag>,
                        },
                        { title: '前置', dataIndex: 'predecessor_ids', width: 90, render: (v: number[]) => v.length ? v.join(',') : '-' },
                        {
                          title: '绑定实验', width: 200,
                          render: (_, n) => {
                            if (n.bound_experiment_id == null) {
                              return (
                                <Button size="small" type="link" icon={<ExperimentOutlined />} onClick={() => setBindNode(n.short_id)}>
                                  绑定实验
                                </Button>
                              )
                            }
                            const expShort = expShortByNode[n.short_id]
                            return expShort
                              ? <a onClick={() => nav(`/experiments/${expShort}`)}>查看实验 {expShort} →</a>
                              : <span>已绑定 #{n.bound_experiment_id}</span>
                          },
                        },
                      ]}
                    />
                  </Card>
                ))}
              </Space>
            ),
          },
          {
            key: 'replay',
            label: '回放',
            children: (
              <Card size="small">
                {!replay ? <Spin /> : replay.events.length === 0 ? (
                  <Typography.Text type="secondary">暂无回放事件</Typography.Text>
                ) : (
                  <Timeline
                    items={replay.events.map((e, i) => {
                      const st = e.status || e.to
                      return {
                        key: i,
                        color: EVENT_COLOR[e.event] || 'gray',
                        children: (
                          <Space direction="vertical" size={0}>
                            <Space>
                              <span>{eventText(e)}</span>
                              {st && <Tag color={STATUS_COLOR[st] || 'default'}>{st}</Tag>}
                            </Space>
                            {e.ts && (
                              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                                {new Date(e.ts).toLocaleString()}
                              </Typography.Text>
                            )}
                          </Space>
                        ),
                      }
                    })}
                  />
                )}
              </Card>
            ),
          },
          {
            key: 'results',
            label: '结果',
            children: (
              <Card size="small">
                {!results ? <Spin /> : (
                  <>
                    <Space style={{ marginBottom: 12 }}>
                      <Tag>数据资产 {dataAssets.length}</Tag>
                      <Tag color="success">可用 {availableCount}</Tag>
                    </Space>
                    {dataAssets.length === 0 ? (
                      <Typography.Text type="secondary">暂无结果数据</Typography.Text>
                    ) : (
                      <Table
                        rowKey="dat" size="small" pagination={false}
                        dataSource={dataAssets}
                        columns={[
                          { title: 'DAT 短编号', dataIndex: 'dat', width: 170, render: (v: string) => <Tag color="cyan">{v}</Tag> },
                          {
                            title: '来源节点', width: 220,
                            render: (_, r) => r.nodeShortId
                              ? <Space><Tag color="purple">{r.nodeShortId}</Tag><span>{r.nodeName}</span></Space>
                              : <Typography.Text type="secondary">任务汇总</Typography.Text>,
                          },
                          {
                            title: '所属实验', width: 140,
                            render: (_, r) => r.expShortId
                              ? <a onClick={() => nav(`/experiments/${r.expShortId}`)}>{r.expShortId}</a>
                              : '-',
                          },
                          {
                            title: '状态', dataIndex: 'status', width: 120,
                            render: (v: string) => v ? <Tag color={STATUS_COLOR[v] || 'default'}>{v}</Tag> : '-',
                          },
                        ]}
                      />
                    )}
                  </>
                )}
              </Card>
            ),
          },
        ]}
      />

      <Modal title="绑定实验" open={!!bindNode} onCancel={() => setBindNode(null)} onOk={doBind}>
        <Typography.Text>输入实验短编号（EXP_xxx）：</Typography.Text>
        <Input value={bindExpId} onChange={(e) => setBindExpId(e.target.value)} placeholder="EXP_xxxxxxxx" style={{ marginTop: 8 }} />
      </Modal>
    </div>
  )
}
