import { Alert, Card, Descriptions, Typography } from 'antd'
import type { RendererProps } from './types'

function asString(raw: unknown): string {
  return typeof raw === 'string' ? raw : raw == null ? '' : String(raw)
}

function field(attrs: Record<string, unknown>, ...names: string[]): unknown {
  for (const n of names) {
    const v = attrs[n]
    if (v != null) return v
  }
  // 兼容嵌套在 { file: {...} } 内的情况
  const nested = attrs.file
  if (nested && typeof nested === 'object') {
    const o = nested as Record<string, unknown>
    for (const n of names) {
      if (o[n] != null) return o[n]
    }
  }
  return undefined
}

const PREVIEW_LIMIT = 4000

/** SinglefileData 渲染器：安全文本预览。 */
export function SinglefileRenderer({ node }: RendererProps) {
  const attrs = node.attributes ?? {}
  const filename = asString(field(attrs, 'filename'))
  const sizeRaw = field(attrs, 'size')
  const size = typeof sizeRaw === 'number' ? sizeRaw : undefined
  const content = asString(field(attrs, 'content', 'text'))
  const truncated = content.length > PREVIEW_LIMIT
  const preview = truncated ? content.slice(0, PREVIEW_LIMIT) : content

  return (
    <Card title="文件预览">
      <Alert
        type="warning"
        showIcon
        style={{ marginBottom: 12 }}
        message="安全预览：仅作文本展示，危险格式不会被执行"
      />
      <Descriptions column={1} size="small" bordered>
        <Descriptions.Item label="文件名">{filename || '-'}</Descriptions.Item>
        <Descriptions.Item label="大小">{size != null ? `${size} bytes` : '-'}</Descriptions.Item>
      </Descriptions>
      <pre
        data-testid="singlefile-preview"
        style={{ marginTop: 12, padding: 8, background: '#fafafa', maxHeight: 320, overflow: 'auto', fontSize: 12, whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}
      >
        {preview || '<空>'}
      </pre>
      {truncated && <Typography.Text type="secondary">…（已截断，仅显示前 {PREVIEW_LIMIT} 字符）</Typography.Text>}
    </Card>
  )
}
