import { useEffect, useState } from 'react'
import { Alert, Card, Col, Row, Statistic, Table, Tag, Typography } from 'antd'
import { useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { BatchSummary } from '../api/types'

const STATUS_COLOR: Record<string, string> = {
  运行中: 'processing',
  已完成: 'success',
  需关注: 'warning',
  已停止: 'default',
  等待资源: 'blue',
  草稿: 'default',
}

export function BatchMonitor() {
  const { batchId } = useParams()
  const nav = useNavigate()
  const [summary, setSummary] = useState<BatchSummary | null>(null)
  const [runs, setRuns] = useState<Record<string, unknown>[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!batchId) return
    Promise.all([api.batchSummary(batchId), api.batchRuns(batchId)])
      .then(([s, r]) => {
        setSummary(s)
        setRuns(r.items)
      })
      .finally(() => setLoading(false))
    // SSE：MVP 后端连接即推送一次快照；此处用轮询 5s 近似实时
    const timer = setInterval(() => {
      api.batchSummary(batchId).then(setSummary).catch(() => {})
    }, 5000)
    return () => clearInterval(timer)
  }, [batchId])

  if (loading) return <Card loading />
  if (!summary) return <Alert type="warning" message="批次不存在" />

  return (
    <div>
      <Typography.Title level={3}>批次监控 · {batchId}</Typography.Title>
      <Row gutter={16} style={{ marginBottom: 16 }}>
        {Object.entries(summary.status_counts).map(([k, v]) => (
          <Col span={4} key={k}>
            <Card>
              <Statistic title={k} value={v} />
            </Card>
          </Col>
        ))}
        {Object.keys(summary.status_counts).length === 0 && (
          <Col><Statistic title="运行数" value={0} /></Col>
        )}
      </Row>
      <Table
        rowKey="short_id"
        dataSource={runs}
        onRow={(r) => ({ onClick: () => nav(`/runs/${(r as { short_id: string }).short_id}`), style: { cursor: 'pointer' } })}
        columns={[
          { title: '名称', dataIndex: 'name' },
          { title: '短编号', dataIndex: 'short_id', render: (v) => <Tag color="blue">{v}</Tag> },
          { title: '状态', dataIndex: 'status', render: (v: string) => <Tag color={STATUS_COLOR[v] || 'default'}>{v}</Tag> },
          { title: '判读', dataIndex: 'judgement' },
          { title: 'exit', dataIndex: 'exit_status' },
        ]}
      />
    </div>
  )
}
