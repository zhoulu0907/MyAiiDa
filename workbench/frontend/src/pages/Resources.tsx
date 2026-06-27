import { useEffect, useState } from 'react'
import { Card, Col, Empty, Row, Spin, Tag, Typography, message } from 'antd'
import { api, extractError } from '../api/client'

interface Computer {
  name: string
  scheduler: string
  transport_type: string
  enabled: boolean
  hostname: string
}

export function Resources() {
  const [computers, setComputers] = useState<Computer[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api
      .computers()
      .then((c) => setComputers(c.items as unknown as Computer[]))
      .catch((e) => message.error(extractError(e)))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <Spin />
  return (
    <div>
      <Typography.Title level={3}>资源中心（只读）</Typography.Title>
      <Typography.Title level={5}>计算资源 (Computer)</Typography.Title>
      {computers.length === 0 ? (
        <Empty description="暂无计算资源" />
      ) : (
        <Row gutter={16}>
          {computers.map((c) => (
            <Col span={8} key={c.name}>
              <Card title={c.name} size="small">
                <p>调度器：<Tag>{c.scheduler}</Tag></p>
                <p>传输：<Tag>{c.transport_type}</Tag></p>
                <p>主机：{c.hostname}</p>
                <p>状态：{c.enabled ? <Tag color="success">已启用</Tag> : <Tag color="default">未启用</Tag>}</p>
              </Card>
            </Col>
          ))}
        </Row>
      )}
      <Typography.Title level={5} style={{ marginTop: 16 }}>
        计算软件 (Code)
      </Typography.Title>
      <Empty description="MVP 阶段通过后端 /codes 只读选择（真实部署后展示）" />
    </div>
  )
}
