import { useEffect, useMemo, useRef, useState } from 'react'
import { Alert, Button, Card, Input, Modal, Select, Space, Spin, Tag, Typography, message } from 'antd'
import {
  ApartmentOutlined,
  ArrowLeftOutlined,
  DeleteOutlined,
  ExperimentOutlined,
  LinkOutlined,
  PlusOutlined,
  SaveOutlined,
} from '@ant-design/icons'
import { useNavigate, useParams } from 'react-router-dom'
import { Graph } from '@antv/g6'
import type { IElementDragEvent, IElementEvent } from '@antv/g6'
import { taskApi } from '../api/research-tasks'
import { extractError } from '../api/client'
import type { GraphNodeData, TaskDetail as TaskDetailT, TaskGraphData } from '../api/research-tasks'

// G6 节点配色：与 TaskDetail 一致（task蓝/stage青/experiment绿/run橙/data灰紫）
const TYPE_COLOR: Record<string, { fill: string; stroke: string }> = {
  task: { fill: '#1677ff', stroke: '#0958d9' },
  stage: { fill: '#13c2c2', stroke: '#08979c' },
  experiment: { fill: '#52c41a', stroke: '#389e0d' },
  run: { fill: '#fa8c16', stroke: '#d46b08' },
  data: { fill: '#722ed1', stroke: '#531dab' },
}
const DEFAULT_NODE_COLOR = { fill: '#8c8c8c', stroke: '#595959' }

const NODE_TYPE_OPTIONS = [
  { value: 'experiment', label: '实验节点' },
  { value: 'calculation', label: '计算节点' },
  { value: 'decision', label: '决策节点' },
  { value: 'manual_approval', label: '人工确认' },
]
const EDITABLE_STATUS = new Set(['草稿', '待执行'])
const NODE_PREFIX = 'node-'
const STAGE_PREFIX = 'stage-'

interface Selection {
  kind: 'node' | 'edge' | null
  id: string
  shortId?: string
  source?: string
  target?: string
}

interface NodeModalState {
  nodeType: string
}

export function TaskDesigner() {
  const { taskId } = useParams<{ taskId: string }>()
  const nav = useNavigate()
  const tsk = taskId ?? ''

  const [detail, setDetail] = useState<TaskDetailT | null>(null)
  const [graphData, setGraphData] = useState<TaskGraphData | null>(null)
  const [loading, setLoading] = useState(true)
  const [readOnly, setReadOnly] = useState(false)
  const [selection, setSelection] = useState<Selection>({ kind: null, id: '' })
  const [connectMode, setConnectMode] = useState(false)

  // 右侧属性面板编辑态
  const [editName, setEditName] = useState('')
  const [editType, setEditType] = useState('experiment')

  // Modal
  const [stageModalOpen, setStageModalOpen] = useState(false)
  const [stageName, setStageName] = useState('')
  const [nodeModal, setNodeModal] = useState<NodeModalState | null>(null)
  const [nodeName, setNodeName] = useState('')
  const [nodeStage, setNodeStage] = useState('')

  const graphRef = useRef<HTMLDivElement>(null)
  const graphInstanceRef = useRef<Graph | null>(null)
  const connectFirstRef = useRef<string | null>(null)
  const dragTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  // latest ref：事件回调读取，避免闭包陈旧
  const nodeByIdRef = useRef<Map<string, GraphNodeData>>(new Map())
  const detailRef = useRef<TaskDetailT | null>(null)
  const readOnlyRef = useRef(false)
  const connectModeRef = useRef(false)
  const selectedRef = useRef<Selection>({ kind: null, id: '' })

  const nodeById = useMemo(() => {
    const m = new Map<string, GraphNodeData>()
    graphData?.nodes.forEach((n) => m.set(n.id, n))
    return m
  }, [graphData])

  // render 期同步 latest ref
  nodeByIdRef.current = nodeById
  detailRef.current = detail
  readOnlyRef.current = readOnly
  connectModeRef.current = connectMode
  selectedRef.current = selection

  const shortIdOf = (gid: string): string | undefined => nodeByIdRef.current.get(gid)?.short_id

  const findNodeDetail = (shortId: string | undefined) => {
    if (!shortId) return null
    for (const s of detailRef.current?.stages ?? []) {
      const n = s.nodes.find((x) => x.short_id === shortId)
      if (n) return { node: n, stage: s }
    }
    return null
  }

  const reload = () => {
    if (!tsk) return
    setLoading(true)
    setSelection({ kind: null, id: '' })
    Promise.all([taskApi.detail(tsk), taskApi.graphData(tsk)])
      .then(([d, g]) => {
        setDetail(d)
        setGraphData(g)
        setReadOnly(!EDITABLE_STATUS.has(d.status))
      })
      .catch((e) => message.error(extractError(e)))
      .finally(() => setLoading(false))
  }
  useEffect(() => {
    reload()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tsk])

  // G6 可编辑画布
  useEffect(() => {
    if (!graphData || !graphRef.current) return
    const container = graphRef.current
    const graph = new Graph({
      container,
      width: container.clientWidth || 900,
      height: 600,
      autoFit: 'view',
      padding: 30,
      data: {
        nodes: graphData.nodes.map((n: GraphNodeData) => ({
          id: n.id,
          data: { type: n.type, label: n.label, short_id: n.short_id ?? '' },
        })),
        edges: graphData.edges.map((e) => ({
          source: e.source,
          target: e.target,
          data: { label: e.label ?? '' },
        })),
      },
      layout: { type: 'dagre', rankdir: 'LR', nodesep: 30, ranksep: 60 },
      node: {
        type: 'rect',
        style: (d) => {
          const t = String(d.data?.type ?? '')
          const c = TYPE_COLOR[t] || DEFAULT_NODE_COLOR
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
    graphInstanceRef.current = graph

    const clearPrev = () => {
      const prev = selectedRef.current
      if (prev.id) graph.setElementState(prev.id, []).catch(() => undefined)
    }

    const selectNode = (id: string) => {
      clearPrev()
      graph.setElementState(id, 'selected').catch(() => undefined)
      const nd = nodeByIdRef.current.get(id)
      setSelection({ kind: 'node', id, shortId: nd?.short_id })
      if (id.startsWith(NODE_PREFIX)) {
        const fd = findNodeDetail(nd?.short_id)
        setEditName(fd?.node.name ?? '')
        setEditType(fd?.node.node_type ?? 'experiment')
      } else if (id.startsWith(STAGE_PREFIX)) {
        const stg = detailRef.current?.stages.find((s) => s.short_id === nd?.short_id)
        setEditName(stg?.name ?? '')
      }
    }

    const selectEdge = (edgeId: string) => {
      clearPrev()
      graph.setElementState(edgeId, 'selected').catch(() => undefined)
      const ed = graph.getElementData(edgeId) as { source?: string; target?: string }
      setSelection({ kind: 'edge', id: edgeId, source: ed.source, target: ed.target })
    }

    const handleConnectPick = (id: string) => {
      if (!id.startsWith(NODE_PREFIX)) {
        message.warning('只能连接任务节点')
        return
      }
      const first = connectFirstRef.current
      if (!first) {
        connectFirstRef.current = id
        message.info('已选起点，点击终点节点完成连线')
        return
      }
      connectFirstRef.current = null
      if (first === id) {
        message.warning('起点与终点相同')
        return
      }
      const srcShort = nodeByIdRef.current.get(first)?.short_id
      const tgtShort = nodeByIdRef.current.get(id)?.short_id
      if (!srcShort || !tgtShort) return
      taskApi
        .addEdge(tsk, srcShort, tgtShort)
        .then(() => {
          message.success('已建立依赖')
          graph.addData({ edges: [{ source: first, target: id, data: { label: '依赖' } }] })
        })
        .catch((e) => {
          const m = extractError(e)
          message.error(m.includes('循环') || m.includes('环') ? '循环依赖' : m)
        })
    }

    const onNodeClick = (evt: IElementEvent) => {
      const id = (evt.target as { id?: string }).id
      if (!id) return
      if (connectModeRef.current) {
        handleConnectPick(id)
        return
      }
      selectNode(id)
    }
    const onEdgeClick = (evt: IElementEvent) => {
      const id = (evt.target as { id?: string }).id
      if (!id) return
      if (connectModeRef.current) return
      selectEdge(id)
    }
    const onCanvasClick = () => {
      if (connectModeRef.current && connectFirstRef.current) {
        connectFirstRef.current = null
      }
      clearPrev()
      setSelection({ kind: null, id: '' })
    }
    const onDragEnd = (evt: IElementDragEvent) => {
      const id = (evt.target as { id?: string }).id
      if (!id || !id.startsWith(NODE_PREFIX) || readOnlyRef.current) return
      const shortId = nodeByIdRef.current.get(id)?.short_id
      if (!shortId) return
      if (dragTimerRef.current) clearTimeout(dragTimerRef.current)
      dragTimerRef.current = setTimeout(() => {
        const pos = graph.getElementPosition(id) as [number, number]
        taskApi.updateNodePosition(tsk, shortId, pos[0], pos[1]).catch((e) => message.error(extractError(e)))
      }, 500)
    }

    graph.on<IElementEvent>('node:click', onNodeClick)
    graph.on<IElementEvent>('edge:click', onEdgeClick)
    graph.on('canvas:click', onCanvasClick)
    graph.on<IElementDragEvent>('node:dragend', onDragEnd)
    graph.render()

    return () => {
      if (dragTimerRef.current) clearTimeout(dragTimerRef.current)
      graph.destroy()
      graphInstanceRef.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [graphData])

  // ---- 工具栏操作 ----
  const doDelete = () => {
    if (readOnly || selection.kind === null) return
    if (selection.kind === 'node') {
      if (selection.id.startsWith(NODE_PREFIX)) {
        const sid = shortIdOf(selection.id)
        if (!sid) return
        taskApi
          .deleteNode(tsk, sid)
          .then(() => {
            message.success('节点已删除')
            reload()
          })
          .catch((e) => message.error(extractError(e)))
      } else if (selection.id.startsWith(STAGE_PREFIX)) {
        const sid = shortIdOf(selection.id)
        if (!sid) return
        taskApi
          .deleteStage(tsk, sid)
          .then(() => {
            message.success('阶段已删除')
            reload()
          })
          .catch((e) => message.error(extractError(e)))
      } else {
        message.warning('该节点不可删除')
      }
    } else if (selection.kind === 'edge') {
      const s = selection.source ?? ''
      const t = selection.target ?? ''
      if (s.startsWith(NODE_PREFIX) && t.startsWith(NODE_PREFIX)) {
        const ss = shortIdOf(s)
        const ts = shortIdOf(t)
        if (!ss || !ts) return
        taskApi
          .deleteEdge(tsk, ss, ts)
          .then(() => {
            message.success('依赖已删除')
            graphInstanceRef.current?.removeData({ edges: [selection.id] })
            setSelection({ kind: null, id: '' })
          })
          .catch((e) => message.error(extractError(e)))
      } else {
        message.warning('仅可删除任务节点间的依赖边')
      }
    }
  }

  const saveLayout = () => {
    if (readOnly || !graphData) return
    const graph = graphInstanceRef.current
    if (!graph) return
    const tasks = graphData.nodes
      .filter((n) => n.id.startsWith(NODE_PREFIX) && n.short_id)
      .map((n) => {
        const pos = graph.getElementPosition(n.id) as [number, number]
        return taskApi.updateNodePosition(tsk, n.short_id as string, pos[0], pos[1])
      })
    if (tasks.length === 0) {
      message.info('无可保存的节点')
      return
    }
    Promise.allSettled(tasks).then((res) => {
      const failed = res.filter((r) => r.status === 'rejected').length
      if (failed === 0) message.success('布局已保存')
      else message.warning(`布局已保存（${failed} 个节点失败）`)
    })
  }

  const submitStage = () => {
    if (!stageName.trim()) {
      message.warning('请输入阶段名称')
      return
    }
    taskApi
      .addStage(tsk, { name: stageName.trim(), order: 0 })
      .then(() => {
        message.success('阶段已添加')
        setStageName('')
        setStageModalOpen(false)
        reload()
      })
      .catch((e) => message.error(extractError(e)))
  }

  const submitNode = () => {
    if (!nodeModal) return
    if (!nodeStage) {
      message.warning('请选择阶段')
      return
    }
    if (!nodeName.trim()) {
      message.warning('请输入节点名称')
      return
    }
    taskApi
      .addNode(tsk, {
        stage_short_id: nodeStage,
        name: nodeName.trim(),
        node_type: nodeModal.nodeType,
        order: 0,
        predecessor_ids: [],
      })
      .then(() => {
        message.success('节点已添加')
        setNodeName('')
        setNodeStage('')
        setNodeModal(null)
        reload()
      })
      .catch((e) => message.error(extractError(e)))
  }

  const saveNodeProps = () => {
    if (selection.kind !== 'node' || !selection.shortId) return
    if (!editName.trim()) {
      message.warning('名称不能为空')
      return
    }
    taskApi
      .updateNode(tsk, selection.shortId, { name: editName.trim(), node_type: editType })
      .then(() => {
        message.success('已保存')
        reload()
      })
      .catch((e) => message.error(extractError(e)))
  }

  const saveStageProps = () => {
    if (selection.kind !== 'node' || !selection.shortId) return
    if (!editName.trim()) {
      message.warning('名称不能为空')
      return
    }
    taskApi
      .updateStage(tsk, selection.shortId, { name: editName.trim() })
      .then(() => {
        message.success('已保存')
        reload()
      })
      .catch((e) => message.error(extractError(e)))
  }

  const toggleConnect = () => {
    setConnectMode((v) => {
      const next = !v
      connectFirstRef.current = null
      if (next) message.info('连线模式：依次点击两个任务节点建立依赖')
      return next
    })
  }

  const stageOptions = (detail?.stages ?? []).map((s) => ({
    value: s.short_id,
    label: `第 ${s.order + 1} 阶段 · ${s.name}`,
  }))

  const selectedNodeIsTask = selection.kind === 'node' && selection.id.startsWith(NODE_PREFIX)
  const selectedNodeIsStage = selection.kind === 'node' && selection.id.startsWith(STAGE_PREFIX)
  const selectedEdgeIsDep =
    selection.kind === 'edge' &&
    (selection.source ?? '').startsWith(NODE_PREFIX) &&
    (selection.target ?? '').startsWith(NODE_PREFIX)

  return (
    <div>
      <Space style={{ marginBottom: 12 }} align="center">
        <Button icon={<ArrowLeftOutlined />} onClick={() => nav('/tasks')}>
          返回
        </Button>
        <Typography.Title level={4} style={{ margin: 0 }}>
          流程编排 · {detail?.name ?? tsk}
        </Typography.Title>
        <Tag color={readOnly ? 'default' : 'green'}>{readOnly ? '只读' : '可编辑'}</Tag>
      </Space>
      {readOnly && (
        <Alert type="warning" message="任务已启动，结构只读" style={{ marginBottom: 12 }} showIcon />
      )}

      <div style={{ display: 'flex', gap: 12, alignItems: 'flex-start' }}>
        <Space direction="vertical" style={{ width: 130 }}>
          <Button icon={<ApartmentOutlined />} block disabled={readOnly} onClick={() => setStageModalOpen(true)}>
            + 阶段
          </Button>
          <Button
            icon={<ExperimentOutlined />}
            block
            disabled={readOnly}
            onClick={() => {
              setNodeModal({ nodeType: 'experiment' })
              setNodeName('')
              setNodeStage('')
            }}
          >
            + 实验节点
          </Button>
          <Button
            icon={<PlusOutlined />}
            block
            disabled={readOnly}
            onClick={() => {
              setNodeModal({ nodeType: 'calculation' })
              setNodeName('')
              setNodeStage('')
            }}
          >
            + 计算节点
          </Button>
          <Button
            icon={<LinkOutlined />}
            block
            disabled={readOnly}
            type={connectMode ? 'primary' : 'default'}
            onClick={toggleConnect}
          >
            {connectMode ? '退出连线' : '连线模式'}
          </Button>
          <Button
            icon={<DeleteOutlined />}
            block
            danger
            disabled={readOnly || selection.kind === null}
            onClick={doDelete}
          >
            删除选中
          </Button>
          <Button icon={<SaveOutlined />} block disabled={readOnly} onClick={saveLayout}>
            保存布局
          </Button>
        </Space>

        <div style={{ flex: 1 }}>
          {loading ? (
            <Spin style={{ display: 'block', padding: 80 }} />
          ) : (
            <div
              ref={graphRef}
              style={{ width: '100%', height: 600, border: '1px solid #f0f0f0', borderRadius: 8 }}
            />
          )}
        </div>

        <Card title="属性" size="small" style={{ width: 280 }}>
          {selection.kind === null && (
            <Typography.Text type="secondary">点击节点或边查看属性</Typography.Text>
          )}
          {selectedNodeIsTask && (
            <Space direction="vertical" style={{ width: '100%' }}>
              <Tag color="purple">{selection.shortId}</Tag>
              <Typography.Text type="secondary">名称</Typography.Text>
              <Input value={editName} onChange={(e) => setEditName(e.target.value)} disabled={readOnly} />
              <Typography.Text type="secondary">类型</Typography.Text>
              <Select
                value={editType}
                onChange={setEditType}
                options={NODE_TYPE_OPTIONS}
                style={{ width: '100%' }}
                disabled={readOnly}
              />
              <Typography.Text type="secondary">
                所属阶段：{findNodeDetail(selection.shortId)?.stage.name ?? '-'}
              </Typography.Text>
              <Button icon={<SaveOutlined />} block disabled={readOnly} onClick={saveNodeProps}>
                保存
              </Button>
            </Space>
          )}
          {selectedNodeIsStage && (
            <Space direction="vertical" style={{ width: '100%' }}>
              <Tag color="cyan">{selection.shortId}</Tag>
              <Typography.Text type="secondary">阶段名称</Typography.Text>
              <Input value={editName} onChange={(e) => setEditName(e.target.value)} disabled={readOnly} />
              <Button icon={<SaveOutlined />} block disabled={readOnly} onClick={saveStageProps}>
                保存
              </Button>
            </Space>
          )}
          {selection.kind === 'edge' && (
            <Space direction="vertical" style={{ width: '100%' }}>
              <Typography.Text type="secondary">边</Typography.Text>
              <div style={{ fontSize: 12, wordBreak: 'break-all' }}>
                {selection.source} → {selection.target}
              </div>
              {selectedEdgeIsDep ? (
                <Button icon={<DeleteOutlined />} block danger disabled={readOnly} onClick={doDelete}>
                  删除依赖
                </Button>
              ) : (
                <Typography.Text type="secondary">该边为结构边，不可删除</Typography.Text>
              )}
            </Space>
          )}
        </Card>
      </div>

      <Modal title="新增阶段" open={stageModalOpen} onCancel={() => setStageModalOpen(false)} onOk={submitStage}>
        <Input
          value={stageName}
          onChange={(e) => setStageName(e.target.value)}
          placeholder="阶段名称"
          onPressEnter={submitStage}
        />
      </Modal>

      <Modal
        title={`新增${nodeModal?.nodeType === 'experiment' ? '实验' : '计算'}节点`}
        open={!!nodeModal}
        onCancel={() => setNodeModal(null)}
        onOk={submitNode}
      >
        {stageOptions.length === 0 ? (
          <Alert type="warning" message="当前无阶段，请先创建阶段" showIcon />
        ) : (
          <>
            <Typography.Text type="secondary">所属阶段</Typography.Text>
            <Select
              value={nodeStage || undefined}
              onChange={setNodeStage}
              options={stageOptions}
              style={{ width: '100%', marginTop: 4 }}
              placeholder="选择阶段"
            />
          </>
        )}
        <Typography.Text type="secondary" style={{ display: 'block', marginTop: 12 }}>
          节点名称
        </Typography.Text>
        <Input
          value={nodeName}
          onChange={(e) => setNodeName(e.target.value)}
          placeholder="节点名称"
          style={{ marginTop: 4 }}
          onPressEnter={submitNode}
        />
      </Modal>
    </div>
  )
}
