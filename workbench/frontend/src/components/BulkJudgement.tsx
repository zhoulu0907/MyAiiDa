import { useState } from 'react'
import { Button, Select, Space, message } from 'antd'
import axios from 'axios'

// 批量判读组件：独立 http 实例（不修改 src/api/client.ts）
const http = axios.create({ baseURL: '/api/workbench' })
http.interceptors.request.use((config) => {
  const token = localStorage.getItem('workbench.token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

export interface BulkJudgementProps {
  shortIds: string[]
  onChanged?: () => void
}

// 按钮文案映射到后端 status 值
const ACTION_STATUS: { label: string; status: string }[] = [
  { label: '待判读', status: 'pending' },
  { label: '可用', status: 'usable' },
  { label: '存疑', status: 'suspicious' },
  { label: '排除', status: 'excluded' },
]

export function BulkJudgement({ shortIds, onChanged }: BulkJudgementProps) {
  const [selected, setSelected] = useState<string[]>([])
  const [busy, setBusy] = useState(false)

  const targets = selected.length > 0 ? selected : shortIds

  async function apply(status: string) {
    if (targets.length === 0) {
      message.warning('请选择至少一个数据资产')
      return
    }
    setBusy(true)
    try {
      await Promise.all(targets.map((id) => http.put(`/data/${id}/judgement`, { status })))
      message.success(`已批量判读 ${targets.length} 项 → ${status}`)
      onChanged?.()
    } catch {
      message.error('批量判读失败')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Space wrap>
      <Select
        mode="multiple"
        allowClear
        style={{ minWidth: 280 }}
        placeholder="选择数据资产（留空则使用全部）"
        value={selected}
        onChange={setSelected}
        options={shortIds.map((id) => ({ label: id, value: id }))}
      />
      {ACTION_STATUS.map((a) => (
        <Button key={a.status} loading={busy} onClick={() => apply(a.status)}>
          {a.label}
        </Button>
      ))}
    </Space>
  )
}
