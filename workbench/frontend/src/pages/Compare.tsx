import { useState } from 'react'
import { Alert, Button, Card, Select, Table, Typography, message } from 'antd'
import { api, extractError } from '../api/client'
import type { DataAsset } from '../api/types'

export function Compare() {
  const [selected, setSelected] = useState<string[]>([])
  const [items, setItems] = useState<DataAsset[]>([])
  const [result, setResult] = useState<{ compatible: boolean; items: Record<string, unknown>[] } | null>(null)
  const [loading, setLoading] = useState(false)

  async function loadOptions() {
    const r = await api.dataCatalog()
    setItems(r.items)
  }
  void loadOptions

  async function doCompare() {
    if (selected.length < 2) {
      message.warning('请至少选择 2 项')
      return
    }
    setLoading(true)
    try {
      const r = await api.compare(selected)
      setResult(r)
      if (!r.compatible) message.error('类型不兼容，无法比较')
    } catch (e) {
      message.error(extractError(e))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <Typography.Title level={3}>结果对比</Typography.Title>
      <Card style={{ marginBottom: 16 }}>
        <Select
          mode="multiple"
          style={{ width: '100%' }}
          placeholder="选择要比较的数据资产（须同类型）"
          onChange={setSelected}
          onFocus={loadOptions}
          options={items.map((i) => ({ value: i.short_id, label: `${i.name} (${i.short_id}) · ${i.type}` }))}
        />
        <Button type="primary" style={{ marginTop: 12 }} loading={loading} onClick={doCompare}>
          比较
        </Button>
      </Card>
      {result && (
        result.compatible ? (
          <Card title="差异对比（科学内容差异 / extras·label 差异）">
            <Table
              rowKey="short_id"
              pagination={false}
              dataSource={result.items as { short_id: string; label: string; attributes: Record<string, unknown> }[]}
              columns={[
                { title: '短编号', dataIndex: 'short_id' },
                { title: '名称', dataIndex: 'label' },
                { title: '属性', dataIndex: 'attributes', render: (v) => <pre style={{ fontSize: 11 }}>{JSON.stringify(v)}</pre> },
              ]}
            />
          </Card>
        ) : (
          <Alert type="error" message="类型不兼容，无法比较" />
        )
      )}
    </div>
  )
}
