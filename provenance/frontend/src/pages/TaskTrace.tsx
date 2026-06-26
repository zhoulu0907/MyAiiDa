import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Button, Card, Col, Input, Row, Space, Statistic, Table, Tag } from 'antd'
import { ProvenanceAPI, type Graph, type GraphNode } from '../api/client'
import GraphView from '../components/GraphView'

export default function TaskTrace() {
  const { taskId } = useParams()
  const navigate = useNavigate()
  const [inputId, setInputId] = useState(taskId ?? 'demo')
  const [tid, setTid] = useState(taskId ?? 'demo')
  const [graph, setGraph] = useState<Graph>({ nodes: [], edges: [] })
  const [actual, setActual] = useState(false)

  useEffect(() => {
    ProvenanceAPI.taskGraph(tid, { only_actual_path: actual }).then(setGraph)
  }, [tid, actual])

  const task = graph.nodes.find((n) => n.node_type === 'task') ?? null
  const execNodes = graph.nodes.filter((n) => n.node_type === 'node')
  const failed = execNodes.filter((n) => n.status === 'failed')
  const statusCount = execNodes.reduce<Record<string, number>>((a, n) => {
    a[n.status as string] = (a[n.status as string] ?? 0) + 1
    return a
  }, {})
  const ioArtifacts = graph.nodes.filter((n) => n.node_type === 'artifact')
  const abnormal = graph.nodes.some(
    (n) => n.node_type === 'state_window' && n.abnormal_flags,
  )

  return (
    <Space direction="vertical" style={{ width: '100%' }} size="large">
      <Space>
        <Input value={inputId} onChange={(e) => setInputId(e.target.value)} placeholder="任务 ID" style={{ width: 240 }} />
        <Button type="primary" onClick={() => setTid(inputId)}>查询</Button>
        <Button onClick={() => setActual((v) => !v)}>{actual ? '显示全部' : '仅实际路径'}</Button>
      </Space>

      <Card title="任务基本信息" extra={abnormal ? <Tag color="red">存在异常状态</Tag> : null}>
        {task ? (
          <Space wrap>
            {([
              ['task_name', '任务'],
              ['status', '状态'],
              ['owner_id', '负责人'],
              ['task_type', '类型'],
              ['start_time', '开始'],
              ['end_time', '结束'],
            ] as const).map(([k, label]) => (
              <Tag key={k}>{label}: {String(task[k] ?? '')}</Tag>
            ))}
          </Space>
        ) : (
          <span>未找到任务 {tid}</span>
        )}
      </Card>

      <Card title="阶段与节点流程图（执行结构：阶段 → 节点；数据血缘请看「追溯图谱」页）">
        {graph.nodes.length ? (
          <GraphView
            data={{
              nodes: graph.nodes.filter(
                (n) => n.node_type === 'task' || n.node_type === 'phase' || n.node_type === 'node',
              ),
              edges: graph.edges.filter((e) => e.edge_type === 'CONTAINS'),
            }}
          />
        ) : (
          <span>无图谱数据</span>
        )}
      </Card>

      <Row gutter={16}>
        {Object.entries(statusCount).map(([k, v]) => (
          <Col key={k}>
            <Statistic title={k} value={v} />
          </Col>
        ))}
      </Row>

      <Card title="执行节点（experiment 节点可进入实验详情）">
        <Table
          size="small"
          pagination={false}
          rowKey="id"
          dataSource={execNodes as GraphNode[]}
          columns={[
            { title: '节点 ID', dataIndex: 'id' },
            { title: '类型', dataIndex: 'exec_type' },
            { title: '名称', dataIndex: 'node_name' },
            {
              title: '状态',
              dataIndex: 'status',
              render: (s) => <Tag color={s === 'failed' ? 'red' : s === 'success' ? 'green' : 'blue'}>{String(s)}</Tag>,
            },
            {
              title: '联动',
              render: (_, r) =>
                r.exec_type === 'experiment' ? (
                  <Button type="link" size="small" style={{ padding: 0 }} onClick={() => navigate(`/experiment/exp_${r.id}`)}>查看实验详情 →</Button>
                ) : null,
            },
          ]}
        />
      </Card>

      <Card title={`异常节点 (${failed.length})`}>
        <Table
          size="small"
          pagination={false}
          rowKey="id"
          dataSource={failed as GraphNode[]}
          columns={[
            { title: '节点', dataIndex: 'id' },
            { title: '错误码', dataIndex: 'error_code' },
            { title: '错误信息', dataIndex: 'error_message' },
          ]}
        />
      </Card>

      <Card title="输入输出数据（点击进入产物详情）">
        <Table
          size="small"
          pagination={false}
          rowKey="id"
          dataSource={ioArtifacts as GraphNode[]}
          onRow={(r) => ({ onClick: () => navigate(`/artifact/${r.id}`), style: { cursor: 'pointer' } })}
          columns={[
            { title: '名称', dataIndex: 'artifact_name' },
            { title: '类型', dataIndex: 'artifact_type' },
            { title: '版本', dataIndex: 'version' },
            { title: '质量', dataIndex: 'quality_status' },
          ]}
        />
      </Card>
    </Space>
  )
}
