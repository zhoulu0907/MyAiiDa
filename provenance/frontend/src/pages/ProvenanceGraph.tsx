import { useState } from 'react'
import { Button, Card, Input, Select, Slider, Space, message } from 'antd'
import { ProvenanceAPI, type Graph } from '../api/client'
import GraphView from '../components/GraphView'

export default function ProvenanceGraph() {
  const [startType, setStartType] = useState('artifact')
  const [startId, setStartId] = useState('demo')
  const [dir, setDir] = useState<'upstream' | 'downstream'>('upstream')
  const [depth, setDepth] = useState(3)
  const [graph, setGraph] = useState<Graph>({ nodes: [], edges: [] })

  const load = () => {
    // 通用溯源：按起点类型分流（task/artifact/node/experiment）
    ProvenanceAPI.lineage(startType, startId, dir, depth).then(setGraph)
  }

  const exportJson = () => {
    const blob = new Blob([JSON.stringify(graph, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'provenance-graph.json'
    a.click()
    URL.revokeObjectURL(url)
    message.success('已导出图谱 JSON')
  }

  return (
    <Space direction="vertical" style={{ width: '100%' }} size="large">
      <Card title="图谱查询">
        <Space wrap align="center">
          <Select value={startType} onChange={setStartType} style={{ width: 140 }} options={['artifact', 'task', 'experiment', 'node'].map((t) => ({ value: t, label: t }))} />
          <Input value={startId} onChange={(e) => setStartId(e.target.value)} placeholder="起点对象 ID" style={{ width: 220 }} />
          <Select value={dir} onChange={(v) => setDir(v)} style={{ width: 120 }} options={[{ value: 'upstream', label: '上游' }, { value: 'downstream', label: '下游' }]} />
          <div style={{ width: 160 }}>
            <span>深度 {depth}</span>
            <Slider min={1} max={5} value={depth} onChange={setDepth} />
          </div>
          <Button type="primary" onClick={load}>查询</Button>
          <Button onClick={exportJson} disabled={!graph.nodes.length}>导出 JSON</Button>
        </Space>
      </Card>
      <Card title="追溯图谱">
        {graph.nodes.length ? <GraphView data={graph} /> : <span>请输入起点对象 ID 并点击查询</span>}
      </Card>
    </Space>
  )
}
