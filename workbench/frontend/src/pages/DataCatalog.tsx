import { useEffect, useState } from 'react'
import { Input, Space, Table, Tag, Typography, message } from 'antd'
import { CloseCircleOutlined } from '@ant-design/icons'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api, extractError } from '../api/client'
import type { DataAsset } from '../api/types'

const JUDGE_COLOR: Record<string, string> = { 可用: 'success', 存疑: 'warning', 排除: 'error', 待判读: 'default' }

export function DataCatalog() {
  const nav = useNavigate()
  const [params, setParams] = useSearchParams()
  const qJudge = params.get('judgement') || ''
  const [items, setItems] = useState<DataAsset[]>([])
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState('')

  useEffect(() => {
    api.dataCatalog(undefined, 500).then((r) => setItems(r.items)).catch((e) => message.error(extractError(e))).finally(() => setLoading(false))
  }, [])

  const filtered = items.filter((i) => {
    const textOk = filter ? i.name.includes(filter) || i.short_id.includes(filter) || i.type.includes(filter) : true
    const judgeOk = qJudge ? i.judgement === qJudge : true
    return textOk && judgeOk
  })

  return (
    <div>
      <Typography.Title level={3}>数据资产目录</Typography.Title>
      <Space style={{ marginBottom: 16 }}>
        <Input.Search placeholder="按名称/短编号/类型筛选" allowClear onChange={(e) => setFilter(e.target.value)} style={{ width: 320 }} />
        {qJudge && (
          <Tag
            color={JUDGE_COLOR[qJudge] || 'default'}
            closable
            closeIcon={<CloseCircleOutlined />}
            onClose={() => { params.delete('judgement'); setParams(params, { replace: true }) }}
          >
            判读：{qJudge}
          </Tag>
        )}
      </Space>
      <Table
        rowKey="short_id" loading={loading} dataSource={filtered}
        onRow={(r) => ({ onClick: () => nav(`/data/${r.short_id}`), style: { cursor: 'pointer' } })}
        columns={[
          { title: '名称', dataIndex: 'name' },
          { title: '短编号', dataIndex: 'short_id', render: (v) => <Tag color="blue">{v}</Tag> },
          { title: '类型', dataIndex: 'type' },
          { title: '判读', dataIndex: 'judgement', render: (v: string) => <Tag color={JUDGE_COLOR[v] || 'default'}>{v}</Tag> },
          { title: '质量', dataIndex: 'quality' },
          { title: '创建者', dataIndex: 'creator' },
          { title: '创建时间', dataIndex: 'created', render: (v: string) => new Date(v).toLocaleDateString() },
        ]}
      />
    </div>
  )
}
