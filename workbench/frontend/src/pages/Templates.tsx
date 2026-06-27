import { useEffect, useState } from 'react'
import { Button, Card, Col, List, Row, Spin, Tag, Typography, message } from 'antd'
import { ExperimentOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { api, extractError } from '../api/client'
import type { Template } from '../api/types'

export function Templates() {
  const nav = useNavigate()
  const [items, setItems] = useState<Template[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.listTemplates().then((r) => setItems(r.items)).catch((e) => message.error(extractError(e))).finally(() => setLoading(false))
  }, [])

  if (loading) return <Spin />

  return (
    <div>
      <Typography.Title level={3}>方案库</Typography.Title>
      <List
        grid={{ gutter: 16, column: 3 }}
        dataSource={items}
        renderItem={(t) => (
          <List.Item>
            <Card
              title={
                <span>
                  <ExperimentOutlined /> {t.name}
                </span>
              }
              actions={[
                <Button type="link" onClick={() => nav(`/experiments/new?t=${t.id}`)}>
                  新建实验
                </Button>,
              ]}
            >
              <p>
                <Tag color="purple">{t.process_type}</Tag> 版本 {t.version}
              </p>
              <Typography.Paragraph type="secondary">{t.scenario}</Typography.Paragraph>
              <Row>
                <Col span={12}>
                  <Typography.Text type="secondary">预计成本</Typography.Text>
                  <div>{t.estimated_cost}</div>
                </Col>
                <Col span={12}>
                  <Typography.Text type="secondary">前置条件</Typography.Text>
                  <div>{t.prerequisites}</div>
                </Col>
              </Row>
            </Card>
          </List.Item>
        )}
      />
    </div>
  )
}
