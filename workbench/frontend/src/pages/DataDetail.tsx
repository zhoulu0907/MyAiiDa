import { useEffect, useState } from 'react'
import { Alert, Button, Card, Descriptions, Space, Spin, Table, Tabs, Tag, Timeline, Typography, message } from 'antd'
import { useNavigate, useParams } from 'react-router-dom'
import { api, extractError } from '../api/client'
import { getRenderer } from '../renderers/registry'

type Detail = Record<string, unknown> & { short_id: string; name: string; type: string; attributes?: Record<string, unknown> }
type LinkRef = { label: string; type: string; link_text?: string; node: { short_id: string | null; name?: string } }
type RepoFile = { name: string; size: number; mime: string; hash: string; download: { endpoint: string; file_key: string } }
type Similar = { same_hash: { short_id: string; name: string }[]; same_name: { short_id: string; name: string }[]; series: unknown[]; cache_source: unknown[]; note?: string }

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
  const [lineage, setLineage] = useState<{ causal_chain: string[]; incoming: LinkRef[]; outgoing: LinkRef[] } | null>(null)
  const [repo, setRepo] = useState<RepoFile[] | null>(null)
  const [similar, setSimilar] = useState<Similar | null>(null)

  useEffect(() => {
    if (!assetId) return
    setLoading(true); setError(''); setData(null); setLineage(null); setRepo(null); setSimilar(null)
    // dataDetail 失败必须单独 catch，否则会拖垮整个 Promise.all 并误显示"资源不存在"
    Promise.all([
      api.dataDetail(assetId).catch((e) => { setError(extractError(e)); return null as Detail | null }),
      api.lineage(assetId).catch(() => null),
      api.repository(assetId).catch(() => null),
      api.similar(assetId).catch(() => null),
    ])
      .then(([d, l, r, s]) => {
        setData(d)
        setLineage(l as typeof lineage)
        setRepo((r as { files: RepoFile[] } | null)?.files ?? null)
        setSimilar(s as Similar | null)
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
                        return <Tag key={i} color="blue" style={{ cursor: p ? 'pointer' : 'default' }} onClick={() => p && nav(p)}>{l.label} · {l.node.name || l.node.short_id} · <Typography.Text type="secondary">{l.link_text || l.type}</Typography.Text></Tag>
                      })}
                    </Space>
                  ) : <Typography.Text type="secondary">无</Typography.Text>}
                </Card>
                <Card title="影响（outgoing · 点击跳转）" size="small">
                  {(lineage?.outgoing as LinkRef[] | undefined)?.length ? (
                    <Space wrap>
                      {(lineage!.outgoing as LinkRef[]).map((l, i) => {
                        const p = refPath(l.node.short_id)
                        return <Tag key={i} color="purple" style={{ cursor: p ? 'pointer' : 'default' }} onClick={() => p && nav(p)}>{l.label} · {l.node.name || l.node.short_id} · <Typography.Text type="secondary">{l.link_text || l.type}</Typography.Text></Tag>
                      })}
                    </Space>
                  ) : <Typography.Text type="secondary">无下游（可能是末端结果）</Typography.Text>}
                </Card>
              </div>
            ),
          },
          { key: 'files', label: '文件', children: (
            <Card title="Repository 文件">
              {repo && repo.length > 0 ? (
                <Table rowKey="name" size="small" pagination={false} dataSource={repo} columns={[
                  { title: '文件名', dataIndex: 'name' },
                  { title: '大小', dataIndex: 'size', render: (v: number) => `${v} B` },
                  { title: 'MIME', dataIndex: 'mime' },
                  { title: 'SHA-256', dataIndex: 'hash', render: (v: string) => <Typography.Text code style={{ fontSize: 11 }}>{v.slice(0, 16)}…</Typography.Text> },
                  { title: '下载', render: (_: unknown, r: RepoFile) => (
                    <Button size="small" onClick={async () => {
                      try {
                        const dl = await api.createDownload(data.short_id, r.download.file_key)
                        window.open(`/api/workbench/downloads/${dl.download_id}`, '_blank')
                      } catch (e) { message.error(extractError(e)) }
                    }}>下载</Button>
                  ) },
                ]} />
              ) : <Typography.Text type="secondary">该资产无 repository 文件内容</Typography.Text>}
            </Card>
          ) },
          { key: 'similar', label: '版本与相似项', children: (
            <div>
              <Card title="相同内容 (same_hash)" size="small" style={{ marginBottom: 12 }}>
                {similar && similar.same_hash.length > 0 ? (
                  <Space wrap>{similar.same_hash.map((s, i) => <Tag key={i} color="blue" style={{ cursor: 'pointer' }} onClick={() => nav(`/data/${s.short_id}`)}>{s.name} ({s.short_id})</Tag>)}</Space>
                ) : <Typography.Text type="secondary">无</Typography.Text>}
              </Card>
              <Card title="同名不同内容 (same_name)" size="small" style={{ marginBottom: 12 }}>
                {similar && similar.same_name.length > 0 ? (
                  <Space wrap>{similar.same_name.map((s, i) => <Tag key={i} color="orange" style={{ cursor: 'pointer' }} onClick={() => nav(`/data/${s.short_id}`)}>{s.name} ({s.short_id})</Tag>)}</Space>
                ) : <Typography.Text type="secondary">无</Typography.Text>}
              </Card>
              {similar?.note && <Alert type="info" message={similar.note} showIcon style={{ marginTop: 8 }} />}
            </div>
          ) },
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
