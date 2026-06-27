import { useState } from 'react'
import { Alert, Button, Card, Select, Statistic, Typography, message } from 'antd'
import { api, extractError } from '../api/client'
import type { DataAsset } from '../api/types'

export function ArchiveExport() {
  const [selected, setSelected] = useState<string[]>([])
  const [items, setItems] = useState<DataAsset[]>([])
  const [plan, setPlan] = useState<Record<string, unknown> | null>(null)
  const [executed, setExecuted] = useState<Record<string, unknown> | null>(null)
  const [loading, setLoading] = useState(false)

  async function loadOptions() {
    const r = await api.dataCatalog()
    setItems(r.items)
  }

  async function doPlan() {
    setLoading(true)
    try {
      const r = await api.archivePlan(selected)
      setPlan(r)
    } catch (e) {
      message.error(extractError(e))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <Typography.Title level={3}>archive 导出</Typography.Title>
      <Card style={{ marginBottom: 16 }}>
        <Select
          mode="multiple"
          style={{ width: '100%' }}
          placeholder="选择要导出的数据资产"
          onChange={setSelected}
          onFocus={loadOptions}
          options={items.map((i) => ({ value: i.short_id, label: `${i.name} (${i.short_id})` }))}
        />
        <Button type="primary" style={{ marginTop: 12 }} loading={loading} onClick={doPlan}>
          预演（test-run）
        </Button>
      </Card>
      {plan && (
        <Card title="预演结果" style={{ marginBottom: 16 }}>
          <Statistic title="子图节点数" value={Number(plan.node_count)} />
          <p>链接数：{String(plan.link_count)} · Computer：{String(plan.computer_count)} · Group：{String(plan.group_count)}</p>
          <Button type="primary" onClick={() => message.info('正式导出请通过后端 /exports/archive/execute（含校验与清单）')}>
            执行导出
          </Button>
        </Card>
      )}
      {executed && <Alert type="success" message="导出完成" description={JSON.stringify(executed)} />}
    </div>
  )
}
