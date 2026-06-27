import { useEffect, useState } from 'react'
import { Alert, Button, Card, Col, Descriptions, Row, Tag, Timeline, Typography, message } from 'antd'
import { useNavigate, useParams } from 'react-router-dom'
import { api, extractError } from '../api/client'
import type { RunDetail } from '../api/types'

export function RunDetailPage() {
  const { runId } = useParams()
  const nav = useNavigate()
  const [run, setRun] = useState<RunDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!runId) return
    setLoading(true); setError(''); setRun(null)
    api
      .runDetail(runId)
      .then(setRun)
      .catch((e) => setError(extractError(e)))
      .finally(() => setLoading(false))
  }, [runId])

  if (loading) return <Card loading />
  if (!run)
    return (
      <Alert
        type={error ? 'error' : 'warning'}
        message={error ? '加载失败' : '运行不存在'}
        description={error || `未找到运行 ${runId}`}
        showIcon
        action={<Button onClick={() => nav('/data')}>返回数据资产目录</Button>}
      />
    )

  return (
    <div>
      <Typography.Title level={3}>
        运行 · {run.name} <Tag>{run.status}</Tag>
      </Typography.Title>
      <Row gutter={16}>
        <Col span={16}>
          <Card title="时间线" style={{ marginBottom: 16 }}>
            <Timeline
              items={run.timeline.map((t, i) => ({
                key: i,
                children: `${t.step} · ${new Date(t.time).toLocaleString()}${t.value ? '（' + t.value + '）' : ''}`,
              }))}
            />
          </Card>
          {run.diagnosis && (
            <Card title="诊断卡（失败原因与建议）" style={{ marginBottom: 16, borderColor: '#ff4d4f' }}>
              <Descriptions column={1} size="small">
                <Descriptions.Item label="失败阶段">{run.diagnosis.stage}</Descriptions.Item>
                <Descriptions.Item label="可能原因">{run.diagnosis.reason}</Descriptions.Item>
                <Descriptions.Item label="影响对象">{run.diagnosis.impact}</Descriptions.Item>
                <Descriptions.Item label="建议动作">{run.diagnosis.action}</Descriptions.Item>
                <Descriptions.Item label="exit status">{run.diagnosis.exit_status}</Descriptions.Item>
              </Descriptions>
            </Card>
          )}
          <Card title="输入 / 输出" style={{ marginBottom: 16 }}>
            <Typography.Text strong>输入：</Typography.Text>
            <ul>
              {run.inputs.length === 0 ? <li>无</li> : run.inputs.map((i) => {
                const p = i.ref.short_id ? (i.ref.short_id.startsWith('RUN-') ? `/runs/${i.ref.short_id}` : `/data/${i.ref.short_id}`) : null
                return <li key={i.name}>{i.name} → {i.ref.type} {i.ref.short_id && <Tag color="blue" style={{ cursor: p ? 'pointer' : 'default' }} onClick={() => p && nav(p)}>{i.ref.short_id}</Tag>}</li>
              })}
            </ul>
            <Typography.Text strong>输出：</Typography.Text>
            <ul>
              {run.outputs.length === 0 ? <li>无</li> : run.outputs.map((o) => {
                const p = o.ref.short_id ? (o.ref.short_id.startsWith('RUN-') ? `/runs/${o.ref.short_id}` : `/data/${o.ref.short_id}`) : null
                return <li key={o.name}>{o.name} → {o.ref.type} {o.ref.short_id && <Tag color="green" style={{ cursor: p ? 'pointer' : 'default' }} onClick={() => p && nav(p)}>{o.ref.short_id}</Tag>}</li>
              })}
            </ul>
          </Card>
        </Col>
        <Col span={8}>
          <Card title="动作">
            <Button
              block
              danger
              style={{ marginBottom: 8 }}
              onClick={async () => {
                try {
                  await api.controlRun(run.short_id, 'kill')
                  message.success('已发送终止')
                } catch (e) {
                  message.error(extractError(e))
                }
              }}
            >
              终止运行
            </Button>
            <Button
              block
              onClick={async () => {
                try {
                  const r = await api.cloneRun(run.short_id, {})
                  message.success(`已克隆为新运行 ${(r as { short_id: string }).short_id}`)
                  nav(`/runs/${(r as { short_id: string }).short_id}`)
                } catch (e) {
                  message.error(extractError(e))
                }
              }}
            >
              克隆并重跑
            </Button>
          </Card>
          <Card title="技术详情" size="small" style={{ marginTop: 16 }}>
            <pre style={{ fontSize: 12 }}>{JSON.stringify(run.technical, null, 2)}</pre>
          </Card>
        </Col>
      </Row>
    </div>
  )
}
