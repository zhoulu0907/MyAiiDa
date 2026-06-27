import { useEffect, useState } from 'react'
import { Alert, Button, Card, Descriptions, Space, Spin, Tabs, Tag, Timeline, Typography, message } from 'antd'
import { useNavigate, useParams } from 'react-router-dom'
import { api, extractError } from '../api/client'
import { getRenderer } from '../renderers/registry'

type Detail = Record<string, unknown> & { short_id: string; name: string; type: string; attributes?: Record<string, unknown> }
type LinkRef = { label: string; type: string; node: { short_id: string | null; name?: string } }

function refPath(shortId: string | null): string | null {
  if (!shortId) return null
  if (shortId.startsWith('RUN-')) return `/runs/${shortId}`
  if (shortId.startsWith('DAT-')) return `/data/${shortId}`
  if (shortId.startsWith('EXP-')) return `/experiments/${shortId}`
  if (shortId.startsWith('GRP-')) return `/datasets`
  return `/data/${shortId}`
}

export function DataDetail() {
  const { assetId } = useParams()
  const nav = useNavigate()
  const [data, setData] = useState<Detail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [lineage, setLineage] = useState<{ causal_chain: string[]; incoming: unknown[]; outgoing: unknown[] } | null>(null)

  useEffect(() => {
    if (!assetId) return
    setLoading(true); setError(''); setData(null); setLineage(null)
    // dataDetail 失败必须单独 catch，否则会拖垮整个 Promise.all 并误显示"资源不存在"
    Promise.all([
      api.dataDetail(assetId).catch((e) => { setError(extractError(e)); return null as Detail | null }),
      api.lineage(assetId).catch(() => null),
    ])
      .then(([d, l]) => {
        setData(d)
        setLineage(l)
      })
      .finally(() => setLoading(false))
  }, [assetId])

  async function setJudgement(status: string) {
    try {
      await api.setJudgement(assetId!, status)
      message.success(`判读已更新为「${status}」`)
      setData((d) => (d ? { ...d, judgement: status } : d))
    } catch (e) {
      message.error(extractError(e))
    }
  }

  if (loading) return <Spin style={{ padding: 40 }} />
  if (!data)
    return (
      <Alert
        type={error ? 'error' : 'warning'}
        message={error ? '加载失败' : '资产不存在'}
        description={error || `未找到短编号 ${assetId} 对应的数据资产`}
        showIcon
        action={<Button onClick={() => nav('/data')}>返回数据资产目录</Button>}
      />
    )

  return (
    <div>
      <Typography.Title level={3}>
        {data.name} <Tag color="blue">{data.short_id}</Tag> <Tag>{data.type}</Tag>
      </Typography.Title>
      <Tabs
        items={[
          {
            key: 'overview',
            label: '概览',
            children: (
              <Descriptions column={2} bordered>
                <Descriptions.Item label="名称">{data.name}</Descriptions.Item>
                <Descriptions.Item label="类型">{data.type}</Descriptions.Item>
                <Descriptions.Item label="质量">{String(data.quality)}</Descriptions.Item>
                <Descriptions.Item label="判读">{String(data.judgement)}</Descriptions.Item>
                <Descriptions.Item label="创建者">{String(data.creator ?? '-')}</Descriptions.Item>
                <Descriptions.Item label="创建时间">{data.created ? new Date(String(data.created)).toLocaleString() : '-'}</Descriptions.Item>
                <Descriptions.Item label="说明" span={2}>{String(data.description ?? '')}</Descriptions.Item>
              </Descriptions>
            ),
          },
          {
            key: 'preview',
            label: '预览',
            children: (() => {
              const R = getRenderer(String(data.node_type))
              return <R node={{ node_type: String(data.node_type), attributes: data.attributes as Record<string, unknown> | undefined, label: data.name }} shortId={data.short_id} />
            })(),
          },
          {
            key: 'lineage',
            label: '来源与影响',
            children: (
              <div>
                <Card title="可读因果链" size="small" style={{ marginBottom: 12 }}>
                  {lineage && lineage.causal_chain.length > 0 ? (
                    <Timeline items={lineage.causal_chain.map((c, i) => ({ key: i, children: c }))} />
                  ) : (
                    <Typography.Text type="secondary">无上游来源（可能是导入或初始数据）</Typography.Text>
                  )}
                </Card>
                <Card title="来源（incoming · 点击跳转）" size="small" style={{ marginBottom: 12 }}>
                  {(lineage?.incoming as LinkRef[] | undefined)?.length ? (
                    <Space wrap>
                      {(lineage!.incoming as LinkRef[]).map((l, i) => {
                        const p = refPath(l.node.short_id)
                        return <Tag key={i} color="blue" style={{ cursor: p ? 'pointer' : 'default' }} onClick={() => p && nav(p)}>{l.label} · {l.node.name || l.node.short_id} ({l.type})</Tag>
                      })}
                    </Space>
                  ) : <Typography.Text type="secondary">无</Typography.Text>}
                </Card>
                <Card title="影响（outgoing · 点击跳转）" size="small">
                  {(lineage?.outgoing as LinkRef[] | undefined)?.length ? (
                    <Space wrap>
                      {(lineage!.outgoing as LinkRef[]).map((l, i) => {
                        const p = refPath(l.node.short_id)
                        return <Tag key={i} color="purple" style={{ cursor: p ? 'pointer' : 'default' }} onClick={() => p && nav(p)}>{l.label} · {l.node.name || l.node.short_id} ({l.type})</Tag>
                      })}
                    </Space>
                  ) : <Typography.Text type="secondary">无下游（可能是末端结果）</Typography.Text>}
                </Card>
              </div>
            ),
          },
          { key: 'files', label: '文件', children: <Card><Typography.Text type="secondary">repository 文件浏览与下载（短时授权）</Typography.Text></Card> },
          { key: 'similar', label: '版本与相似项', children: <Card><Typography.Text type="secondary">同 hash / 同系列修订</Typography.Text></Card> },
          {
            key: 'governance',
            label: '讨论与治理',
            children: (
              <Card title="研究判读">
                <Space>
                  <span>当前：{String(data.judgement)}</span>
                  {['待判读', '可用', '存疑', '排除'].map((s) => (
                    <Button key={s} size="small" onClick={() => setJudgement(s)}>{s}</Button>
                  ))}
                </Space>
              </Card>
            ),
          },
          {
            key: 'technical',
            label: '技术信息',
            children: (
              <Card>
                <pre style={{ fontSize: 12 }}>{JSON.stringify({ pk: data.pk, uuid: data.uuid, node_type: data.node_type, attributes: data.attributes }, null, 2)}</pre>
              </Card>
            ),
          },
        ]}
      />
    </div>
  )
}
