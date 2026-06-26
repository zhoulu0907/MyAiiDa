import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Button, Card, Descriptions, Input, Space, Table, Tag } from 'antd'
import { ProvenanceAPI, type Graph, type GraphNode } from '../api/client'
import GraphView from '../components/GraphView'

export default function ArtifactDetail() {
  const { artifactId } = useParams()
  const navigate = useNavigate()
  const [inputId, setInputId] = useState(artifactId ?? 'demo')
  const [aid, setAid] = useState(artifactId ?? 'demo')
  const [artifact, setArtifact] = useState<Record<string, unknown> | null>(null)
  const [upstream, setUpstream] = useState<Graph>({ nodes: [], edges: [] })
  const [downstream, setDownstream] = useState<Graph>({ nodes: [], edges: [] })

  useEffect(() => {
    ProvenanceAPI.artifact(aid).then(setArtifact).catch(() => setArtifact(null))
    ProvenanceAPI.upstream(aid).then(setUpstream)
    ProvenanceAPI.downstream(aid).then(setDownstream)
  }, [aid])

  const upNodes = upstream.nodes.filter((n) => n.id !== aid)
  const downNodes = downstream.nodes.filter((n) => n.id !== aid)
  const rowLink = (r: GraphNode) => ({
    onClick: () => r.node_type === 'artifact' && navigate(`/artifact/${r.id}`),
    style: { cursor: r.node_type === 'artifact' ? 'pointer' : 'default' },
  })
  const linkCol = {
    title: '联动',
    render: (_: unknown, r: GraphNode) =>
      r.node_type === 'artifact' ? <a>查看产物 →</a> : null,
  }

  return (
    <Space direction="vertical" style={{ width: '100%' }} size="large">
      <Space>
        <Input value={inputId} onChange={(e) => setInputId(e.target.value)} placeholder="数据产物 ID" style={{ width: 300 }} />
        <Button type="primary" onClick={() => setAid(inputId)}>查询</Button>
      </Space>

      <Card title="基本信息">
        {artifact ? (
          <Descriptions column={2} size="small">
            {(['artifact_name', 'artifact_type', 'storage_type', 'storage_uri', 'checksum', 'size_bytes', 'version', 'owner_id', 'created_by_node_id', 'created_at'] as const).map((k) => (
              <Descriptions.Item key={k} label={k}>{String(artifact[k] ?? '')}</Descriptions.Item>
            ))}
            <Descriptions.Item label="质量">
              <Tag color={artifact.quality_status === 'valid' ? 'green' : 'orange'}>{String(artifact.quality_status ?? 'unknown')}</Tag>
            </Descriptions.Item>
          </Descriptions>
        ) : (
          <div>
            <div>未找到产物 <b>{aid}</b>（产物详情需用 artifact_id，如 report_cal_20260106_000_N6）</div>
            {aid && !/^(raw|processed|report|feature|log|image|script|config|dataset|model|inference)_/.test(aid) && (
              <div style={{ marginTop: 8 }}>
                「{aid}」看起来是任务 ID，产物由任务的节点生成。
                <Link to={`/task/${aid}`}>前往任务追溯页查看其包含的数据产物 →</Link>
              </div>
            )}
          </div>
        )}
      </Card>

      <Card title="生成来源（上游，点击 artifact 可继续追溯）">
        <Table
          size="small"
          pagination={false}
          rowKey="id"
          dataSource={upNodes as GraphNode[]}
          onRow={rowLink}
          columns={[
            { title: '类型', dataIndex: 'node_type' },
            { title: 'ID', dataIndex: 'id' },
            { title: '名称', dataIndex: 'artifact_name' },
            linkCol,
          ]}
        />
      </Card>

      <Card title="使用去向（下游，点击 artifact 可追踪影响）">
        <Table
          size="small"
          pagination={false}
          rowKey="id"
          dataSource={downNodes as GraphNode[]}
          onRow={rowLink}
          columns={[
            { title: '类型', dataIndex: 'node_type' },
            { title: 'ID', dataIndex: 'id' },
            { title: '名称', dataIndex: 'artifact_name' },
            linkCol,
          ]}
        />
      </Card>

      <Card title="上下游图谱">
        {upstream.nodes.length ? <GraphView data={upstream} /> : <span>无图谱数据</span>}
      </Card>
    </Space>
  )
}
