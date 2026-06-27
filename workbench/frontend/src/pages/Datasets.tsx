import { useEffect, useState } from 'react'
import { Button, Card, Descriptions, Form, Input, Modal, Select, Table, Tag, Typography, message } from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import { extractError } from '../api/client'
import { datasetsApi } from '../api/datasets'
import type { DatasetItem, DatasetRelease } from '../api/datasets'

export function Datasets() {
  const [items, setItems] = useState<DatasetItem[]>([])
  const [loading, setLoading] = useState(true)
  const [createOpen, setCreateOpen] = useState(false)
  const [form] = Form.useForm()

  // 成员多选选项来源
  const [memberOptions, setMemberOptions] = useState<{ label: string; value: string }[]>([])

  // 发布快照结果展示
  const [release, setRelease] = useState<DatasetRelease | null>(null)
  const [releaseOpen, setReleaseOpen] = useState(false)

  const load = () =>
    datasetsApi
      .list()
      .then((r) => setItems(r.items))
      .finally(() => setLoading(false))

  const loadMembers = () =>
    datasetsApi
      .catalog()
      .then((r) => setMemberOptions(r.items.map((d) => ({ label: `${d.name} (${d.short_id})`, value: d.short_id }))))
      .catch(() => {
        /* 选项加载失败不阻塞页面 */
      })

  useEffect(() => {
    load()
    loadMembers()
  }, [])

  async function create(values: {
    name: string
    purpose?: string
    quality_gate?: string
    member_short_ids?: string[]
  }) {
    try {
      await datasetsApi.create({
        name: values.name,
        purpose: values.purpose,
        quality_gate: values.quality_gate,
        member_short_ids: values.member_short_ids ?? [],
      })
      message.success('数据集已创建')
      setCreateOpen(false)
      form.resetFields()
      load()
    } catch (e) {
      message.error(extractError(e))
    }
  }

  async function publish(row: DatasetItem) {
    try {
      const r = await datasetsApi.release(row.short_id)
      setRelease(r)
      setReleaseOpen(true)
    } catch (e) {
      message.error(extractError(e))
    }
  }

  return (
    <div>
      <Typography.Title level={3}>数据集</Typography.Title>
      <Button
        icon={<PlusOutlined />}
        type="primary"
        onClick={() => setCreateOpen(true)}
        style={{ marginBottom: 16 }}
      >
        新建数据集
      </Button>
      <Card>
        <Table
          rowKey="short_id"
          loading={loading}
          dataSource={items}
          pagination={false}
          columns={[
            { title: '名称', dataIndex: 'name' },
            { title: '短编号', dataIndex: 'short_id', render: (v) => <Tag color="blue">{v}</Tag> },
            { title: '类型', dataIndex: 'type' },
            { title: '成员数', dataIndex: 'members' },
            { title: '用途', dataIndex: 'purpose' },
            { title: '质量门槛', dataIndex: 'quality_gate' },
            {
              title: '操作',
              render: (_v, row) => (
                <Button size="small" onClick={() => publish(row)}>
                  发布快照
                </Button>
              ),
            },
          ]}
        />
      </Card>

      <Modal title="新建数据集" open={createOpen} onCancel={() => setCreateOpen(false)} onOk={() => form.submit()}>
        <Form form={form} layout="vertical" onFinish={create}>
          <Form.Item name="name" label="数据集名称" rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          <Form.Item name="purpose" label="用途">
            <Input.TextArea />
          </Form.Item>
          <Form.Item name="quality_gate" label="质量门槛">
            <Input placeholder="例如：meets_minimum / passed" />
          </Form.Item>
          <Form.Item name="member_short_ids" label="成员（数据资产）">
            <Select mode="multiple" options={memberOptions} placeholder="选择数据资产" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal title="发布快照" open={releaseOpen} onCancel={() => setReleaseOpen(false)} footer={null}>
        {release && (
          <>
            <Descriptions column={1} size="small" bordered>
              <Descriptions.Item label="数据集">{release.dataset_short_id}</Descriptions.Item>
              <Descriptions.Item label="版本">{release.version}</Descriptions.Item>
              <Descriptions.Item label="成员 UUID 数">{release.member_uuids.length}</Descriptions.Item>
              <Descriptions.Item label="成员哈希键数">{Object.keys(release.member_hashes).length}</Descriptions.Item>
              <Descriptions.Item label="发布者">{release.created_by}</Descriptions.Item>
            </Descriptions>
            <Typography.Paragraph type="secondary" style={{ marginTop: 12 }}>
              发布快照不可变，后续增删须新版本。
            </Typography.Paragraph>
          </>
        )}
      </Modal>
    </div>
  )
}
