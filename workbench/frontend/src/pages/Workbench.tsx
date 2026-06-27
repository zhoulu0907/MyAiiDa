import { useEffect, useState } from 'react'
import { Alert, Card, Col, Row, Spin, Statistic, Timeline, Typography, message } from 'antd'
import { api, extractError } from '../api/client'

interface Summary {
  todo: number
  running: number
  running_experiments?: number
  running_tasks?: number
  failed: number
  pending_judgement: number
  activity?: { action: string; business_action?: string; actor: string; at: string; target: string }[]
}

// GAP-MVP §5.1：将 audit action 转为业务文案
function actionToText(action: string, target: string): string {
  switch (action) {
    case 'experiment.submit':
      return `提交了实验 ${target}`
    case 'run.clone':
      return `克隆并重跑了运行 ${target}`
    case 'judgement.set':
      return `设置了结果判读 ${target}`
    case 'project.create':
      return `创建了项目 ${target}`
    case 'dataset.release':
      return `发布了数据集 ${target}`
    default:
      return `更新了对象 ${target}`
  }
}

export function Workbench() {
  const [data, setData] = useState<Summary | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.workbenchSummary().then((d) => setData(d as unknown as Summary)).catch((e) => message.error(extractError(e))).finally(() => setLoading(false))
  }, [])

  if (loading) return <Spin />
  if (!data) return <Alert type="error" message="加载失败" />

  // 接真实 API 指标（running_experiments/running_tasks）
  const runningExperiments = data.running_experiments ?? data.running ?? 0
  const runningTasks = data.running_tasks ?? 0

  return (
    <div>
      <Typography.Title level={3}>我的工作台</Typography.Title>
      <Row gutter={16}>
        <Col span={6}>
          <Card>
            <Statistic title="实验运行中" value={runningExperiments} />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic title="任务运行中" value={runningTasks} />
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
                  <strong>{a.actor}</strong> {a.business_action || actionToText(a.action, a.target)} · {new Date(a.at).toLocaleString()}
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
