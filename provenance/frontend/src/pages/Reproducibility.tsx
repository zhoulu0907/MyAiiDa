import { useState } from 'react'
import { Alert, Button, Card, Collapse, Form, Input, Select, Switch } from 'antd'
import { ProvenanceAPI } from '../api/client'

export default function Reproducibility() {
  const [pkg, setPkg] = useState<any>(null)
  const [loading, setLoading] = useState(false)

  const submit = (v: any) => {
    setLoading(true)
    ProvenanceAPI.reproducibility({ ...v, format: 'json' })
      .then(setPkg)
      .finally(() => setLoading(false))
  }

  return (
    <Card title="复现包生成">
      <Form layout="inline" onFinish={submit} initialValues={{ target_type: 'task', include_files: false, include_logs: true, include_state_summary: true }}>
        <Form.Item name="target_type" label="对象类型">
          <Select options={['task', 'experiment', 'node'].map((t) => ({ value: t, label: t }))} />
        </Form.Item>
        <Form.Item name="target_id" label="对象 ID" rules={[{ required: true }]}>
          <Input placeholder="例如 t" />
        </Form.Item>
        <Form.Item name="include_files" label="包含文件" valuePropName="checked"><Switch /></Form.Item>
        <Form.Item name="include_logs" label="包含日志" valuePropName="checked"><Switch /></Form.Item>
        <Form.Item name="include_state_summary" label="状态摘要" valuePropName="checked"><Switch /></Form.Item>
        <Form.Item>
          <Button type="primary" htmlType="submit" loading={loading}>生成复现包</Button>
        </Form.Item>
      </Form>

      {pkg?.note && <Alert style={{ marginTop: 16 }} type="info" message={pkg.note} showIcon />}
      {pkg && (
        <Collapse
          style={{ marginTop: 16 }}
          items={[
            {
              key: 'pkg',
              label: `复现包：${pkg.meta.target_type} / ${pkg.meta.target_id}（生成于 ${pkg.meta.generated_at}）`,
              children: <pre style={{ maxHeight: 520, overflow: 'auto', margin: 0 }}>{JSON.stringify(pkg, null, 2)}</pre>,
            },
          ]}
        />
      )}
    </Card>
  )
}
