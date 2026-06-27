import { useEffect, useState } from 'react'
import { Alert, Card, Col, Row, Spin, Statistic, Timeline, Typography, message } from 'antd'
import { api, extractError } from '../api/client'

interface Summary {
  todo: number
  running: number
  failed: number
  pending_judgement: number
  activity?: { action: string; actor: string; at: string; target: string }[]
}

export function Workbench() {
  const [data, setData] = useState<Summary | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.workbenchSummary().then((d) => setData(d as unknown as Summary)).catch((e) => message.error(extractError(e))).finally(() => setLoading(false))
  }, [])

  if (loading) return <Spin />
  if (!data) return <Alert type="error" message="加载失败" />

  return (
    <div>
      <Typography.Title level={3}>我的工作台</Typography.Title>
      <Row gutter={16}>
        <Col span={6}>
          <Card>
            <Statistic title="正在运行" value={data.running} />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic title="待我处理" value={data.todo} />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic title="失败需处理" value={data.failed} valueStyle={{ color: '#cf1322' }} />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic title="待判读结果" value={data.pending_judgement} />
          </Card>
        </Col>
      </Row>
      <Card title="近期活动" style={{ marginTop: 16 }}>
        {data.activity && data.activity.length > 0 ? (
          <Timeline
            items={data.activity.map((a, i) => ({
              key: i,
              children: (
                <span>
                  <strong>{a.actor}</strong> 执行了 <strong>{a.action}</strong>（对象 {a.target}） · {new Date(a.at).toLocaleString()}
                </span>
              ),
            }))}
          />
        ) : (
          <Typography.Text type="secondary">暂无活动</Typography.Text>
        )}
      </Card>
    </div>
  )
}
