import { useState } from 'react'
import { Alert, Card, Input, Space, Table, Tag, Typography, message } from 'antd'
import { SearchOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import axios from 'axios'

const http = axios.create({ baseURL: '/api/workbench' })
http.interceptors.request.use((c) => { const t = localStorage.getItem('workbench.token'); if (t) c.headers.Authorization = `Bearer ${t}`; return c })

interface SearchItem {
  short_id: string
  name: string
  type: string
  judgement?: string
  quality?: string
  created?: string
}
interface SearchResult {
  parsed: Record<string, unknown>
  items: SearchItem[]
  count: number
}

// TC-MVP-DATA-001 数据检索/血缘（P1）
export function DataSearch() {
  const nav = useNavigate()
  const [query, setQuery] = useState('')
  const [result, setResult] = useState<SearchResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function doSearch() {
    if (!query.trim()) {
      message.warning('请输入搜索条件，如：类型:StructureData 本周')
      return
    }
    setLoading(true); setError(''); setResult(null)
    try {
      const { data } = await http.post<SearchResult>('/search', { query })
      setResult(data)
    } catch (e: unknown) {
      const msg = (e as { response?: { data?: { detail?: { message?: string } } } }).response?.data?.detail?.message
        ?? (e as Error).message ?? '搜索失败'
      setError(msg)
    } finally {
      setLoading(false)
    }
  }

  const parsed = result?.parsed
  const parsedTags = parsed ? Object.entries(parsed).filter(([, v]) => v && v !== false).map(([k, v]) => `${k}:${v}`) : []

  return (
    <div>
      <Typography.Title level={3}>数据检索</Typography.Title>
      <Typography.Paragraph type="secondary">
        受控筛选表达式，支持：项目:名称 类型:StructureData 状态:失败 创建者:邮箱 本周
      </Typography.Paragraph>
      <Space.Compact style={{ width: '100%', marginBottom: 16 }}>
        <Input
          prefix={<SearchOutlined />}
          placeholder="如：类型:StructureData 本周"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onPressEnter={doSearch}
        />
      </Space.Compact>

      {error && <Alert type="error" message={error} style={{ marginBottom: 16 }} showIcon />}

      {parsedTags.length > 0 && (
        <Card title="已解析条件" size="small" style={{ marginBottom: 16 }}>
          <Space wrap>
            {parsedTags.map((t) => <Tag key={t} color="blue">{t}</Tag>)}
          </Space>
        </Card>
      )}

      <Card title={`搜索结果 ${result ? `(${result.count})` : ''}`}>
        <Table
          rowKey="short_id"
          loading={loading}
          dataSource={result?.items || []}
          onRow={(r) => ({ onClick: () => nav(`/data/${r.short_id}`), style: { cursor: 'pointer' } })}
          columns={[
            { title: '名称', dataIndex: 'name' },
            { title: '短编号', dataIndex: 'short_id', render: (v) => <Tag color="blue">{v}</Tag> },
            { title: '类型', dataIndex: 'type' },
            { title: '判读', dataIndex: 'judgement' },
            { title: '质量', dataIndex: 'quality' },
          ]}
        />
      </Card>
    </div>
  )
}
