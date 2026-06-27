import { Card, Tag, Typography } from 'antd'
import type { RendererProps } from './types'

/** 通用降级渲染器：node_type + attributes JSON。 */
export function GenericRenderer({ node }: RendererProps) {
  return (
    <Card title="通用视图">
      <Typography.Paragraph>
        <Tag color="blue">{node.node_type}</Tag>
      </Typography.Paragraph>
      <pre style={{ padding: 8, background: '#fafafa', fontSize: 12, maxHeight: 360, overflow: 'auto', whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
        {JSON.stringify(node.attributes ?? {}, null, 2)}
      </pre>
    </Card>
  )
}
