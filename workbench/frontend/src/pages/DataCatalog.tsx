import { useEffect, useState } from 'react'
import { Input, Table, Tag, Typography } from 'antd'
import { useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import type { DataAsset } from '../api/types'

export function DataCatalog() {
  const nav = useNavigate()
  const [items, setItems] = useState<DataAsset[]>([])
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState('')

  useEffect(() => {
    api.dataCatalog().then((r) => setItems(r.items)).finally(() => setLoading(false))
  }, [])

  const filtered = filter ? items.filter((i) => i.name.includes(filter) || i.short_id.includes(filter) || i.type.includes(filter)) : items

  return (
    <div>
      <Typography.Title level={3}>数据资产目录</Typography.Title>
      <Input.Search placeholder="按名称/短编号/类型筛选" allowClear onChange={(e) => setFilter(e.target.value)} style={{ width: 320, marginBottom: 16 }} />
      <Table
        rowKey="short_id"
        loading={loading}
        dataSource={filtered}
        onRow={(r) => ({ onClick: () => nav(`/data/${r.short_id}`), style: { cursor: 'pointer' } })}
        columns={[
          { title: '名称', dataIndex: 'name' },
          { title: '短编号', dataIndex: 'short_id', render: (v) => <Tag color="blue">{v}</Tag> },
          { title: '类型', dataIndex: 'type' },
          { title: '质量', dataIndex: 'quality' },
          { title: '判读', dataIndex: 'judgement' },
          { title: '创建者', dataIndex: 'creator' },
          { title: '创建时间', dataIndex: 'created', render: (v: string) => new Date(v).toLocaleString() },
        ]}
      />
    </div>
  )
}
