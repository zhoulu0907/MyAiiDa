import { useState } from 'react'
import { Alert, Button, Card, Descriptions, Steps, Typography, Upload, message } from 'antd'
import { InboxOutlined } from '@ant-design/icons'
import { api, extractError } from '../api/client'

const { Dragger } = Upload

export function ArchiveImport() {
  const [plan, setPlan] = useState<Record<string, unknown> | null>(null)
  const [executed, setExecuted] = useState<Record<string, unknown> | null>(null)
  const [busy, setBusy] = useState(false)

  async function upload(file: File, kind: 'plan' | 'execute') {
    setBusy(true)
    try {
      const r = kind === 'plan' ? await api.archiveImportPlan(file) : await api.archiveImportExecute(file)
      if (kind === 'plan') setPlan(r)
      else setExecuted(r)
      message.success(kind === 'plan' ? '预演完成' : '导入完成')
    } catch (e) {
      message.error(extractError(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <Typography.Title level={3}>archive 导入</Typography.Title>
      <Steps current={plan ? (executed ? 2 : 1) : 0} items={[{ title: '上传归档' }, { title: '预演(test-run)' }, { title: '正式导入' }]} style={{ marginBottom: 24 }} />
      <Card>
        <Dragger
          accept=".aiida"
          multiple={false}
          showUploadList={false}
          beforeUpload={(file) => {
            upload(file, 'plan')
            return false
          }}
        >
          <p className="ant-upload-drag-icon"><InboxOutlined /></p>
          <p className="ant-upload-text">点击或拖拽 .aiida 归档文件到此处</p>
          <p className="ant-upload-hint">先预演（test-run）查看统计，再正式导入</p>
        </Dragger>
      </Card>

      {plan && (
        <Card title="预演结果（test-run）" style={{ marginTop: 16 }}>
          <Descriptions column={2} size="small">
            <Descriptions.Item label="文件大小">{String(plan.size_bytes)} bytes</Descriptions.Item>
            <Descriptions.Item label="节点数">{String(plan.node_count)}</Descriptions.Item>
            <Descriptions.Item label="链接数">{String(plan.link_count)}</Descriptions.Item>
            <Descriptions.Item label="Computer">{String(plan.computer_count)}</Descriptions.Item>
          </Descriptions>
          <Button type="primary" loading={busy} style={{ marginTop: 12 }} onClick={() => message.info('请重新上传同一文件执行导入')}>
            执行正式导入
          </Button>
        </Card>
      )}
      {executed && (
        <Card title="导入报告" style={{ marginTop: 16 }}>
          <Alert
            type={String(executed.imported) === 'True' ? 'success' : 'warning'}
            message={String(executed.message)}
            description={<Descriptions column={2} size="small">
              <Descriptions.Item label="imported">{String(executed.imported)}</Descriptions.Item>
              <Descriptions.Item label="新增节点">{String((executed.report as Record<string, unknown>)?.new_nodes ?? '-')}</Descriptions.Item>
            </Descriptions>}
          />
        </Card>
      )}
    </div>
  )
}
