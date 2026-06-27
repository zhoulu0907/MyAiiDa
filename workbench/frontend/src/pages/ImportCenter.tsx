import { useState } from 'react'
import { Alert, Card, Steps, Typography, Upload, message } from 'antd'
import { InboxOutlined } from '@ant-design/icons'
import { api, extractError } from '../api/client'

const { Dragger } = Upload

export function ImportCenter() {
  const [result, setResult] = useState<Record<string, unknown> | null>(null)

  return (
    <div>
      <Typography.Title level={3}>导入中心</Typography.Title>
      <Steps
        current={result ? 2 : 0}
        items={[
          { title: '选择来源' },
          { title: '类型识别与去重' },
          { title: '导入报告' },
        ]}
        style={{ marginBottom: 24 }}
      />
      <Card>
        <Dragger
          accept="*"
          multiple={false}
          showUploadList={false}
          customRequest={async (opts) => {
            const { file, onSuccess, onError } = opts
            try {
              const r = await api.importFile(file as File)
              setResult(r)
              onSuccess?.(r)
              message.success('导入完成')
            } catch (e) {
              onError?.(e as Error)
              message.error(extractError(e))
            }
          }}
        >
          <p className="ant-upload-drag-icon"><InboxOutlined /></p>
          <p className="ant-upload-text">点击或拖拽文件到此处导入</p>
          <p className="ant-upload-hint">系统将识别候选类型并检测重复内容</p>
        </Dragger>
      </Card>
      {result && (
        <Card title="导入报告" style={{ marginTop: 16 }}>
          <Alert
            type={result.dedup === '完全相同' ? 'warning' : 'success'}
            message={String(result.message)}
            description={
              <ul>
                <li>类型：{String(result.type)}</li>
                <li>去重：{String(result.dedup)}</li>
                {result.short_id ? <li>短编号：{String(result.short_id)}</li> : null}
                {result.reused_short_id ? <li>复用已有：{String(result.reused_short_id)}</li> : null}
              </ul>
            }
          />
        </Card>
      )}
    </div>
  )
}
