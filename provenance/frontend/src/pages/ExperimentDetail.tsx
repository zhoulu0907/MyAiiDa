import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Alert, Button, Card, Descriptions, Empty, Input, Space, Table } from 'antd'
import { ProvenanceAPI } from '../api/client'

export default function ExperimentDetail() {
  const { experimentId } = useParams()
  const navigate = useNavigate()
  const [inputId, setInputId] = useState(experimentId ?? 'demo')
  const [eid, setEid] = useState(experimentId ?? 'demo')
  const [detail, setDetail] = useState<any>(null)

  useEffect(() => {
    ProvenanceAPI.experiment(eid).then(setDetail).catch(() => setDetail(null))
  }, [eid])

  const search = (
    <Space>
      <Input value={inputId} onChange={(e) => setInputId(e.target.value)} placeholder="实验 ID（如 exp_cal_20260106_000_N1）" style={{ width: 320 }} />
      <Button type="primary" onClick={() => setEid(inputId)}>查询</Button>
    </Space>
  )

  if (!detail) {
    const looksLikeTask = eid && !eid.startsWith('exp_')
    return (
      <Space direction="vertical" style={{ width: '100%' }}>
        {search}
        <Empty
          description={
            <div>
              <div>未找到实验 <b>{eid}</b>（实验详情需用 experiment_id，如 exp_cal_20260106_000_N1）</div>
              {looksLikeTask && (
                <div style={{ marginTop: 8 }}>
                  「{eid}」看起来是任务 ID，实验挂在任务的 experiment 节点下。
                  <Link to={`/task/${eid}`}>前往任务追溯页查看其包含的实验 →</Link>
                </div>
              )}
            </div>
          }
        />
      </Space>
    )
  }
  const exp = detail.experiment
  const node = detail.node
  const taskId = node?.task_id
  const abnormal = (detail.state_windows ?? []).some(
    (s: any) => s.abnormal_flags && Object.keys(s.abnormal_flags).length,
  )

  return (
    <Space direction="vertical" style={{ width: '100%' }} size="large">
      {search}
      <Card
        title="实验元信息"
        extra={taskId ? <Link to={`/task/${taskId}`}><Button>← 返回任务 {taskId}</Button></Link> : null}
      >
        <Descriptions column={2} size="small">
          {[
            ['experiment_id', 'ID'],
            ['experiment_type', '类型'],
            ['purpose', '目的'],
            ['quality_status', '质量'],
            ['device_group_id', '设备组'],
            ['quality_score', '质量评分'],
          ].map(([k, label]) => (
            <Descriptions.Item key={k} label={label}>{String(exp?.[k] ?? '')}</Descriptions.Item>
          ))}
          <Descriptions.Item label="所属执行节点">{node?.node_id}</Descriptions.Item>
          <Descriptions.Item label="所属任务">
            {taskId ? <Link to={`/task/${taskId}`}>{taskId}</Link> : null}
          </Descriptions.Item>
        </Descriptions>
        {abnormal && <Alert style={{ marginTop: 12 }} type="warning" message="存在异常状态窗口" showIcon />}
      </Card>

      <Card title="数据产物（点击进入产物详情 / 上下游）">
        {detail.artifacts?.length ? (
          <Table
            size="small"
            pagination={false}
            rowKey="artifact_id"
            dataSource={detail.artifacts}
            onRow={(r: any) => ({ onClick: () => navigate(`/artifact/${r.artifact_id}`), style: { cursor: 'pointer' } })}
            columns={[
              { title: '产物 ID', dataIndex: 'artifact_id' },
              { title: '名称', dataIndex: 'artifact_name' },
              { title: '类型', dataIndex: 'artifact_type' },
              { title: '质量', dataIndex: 'quality_status' },
            ]}
          />
        ) : (
          <Empty />
        )}
      </Card>

      <Card title="参数集">{detail.parameters?.length ? <pre style={{ margin: 0 }}>{JSON.stringify(detail.parameters, null, 2)}</pre> : <Empty />}</Card>
      <Card title="配置快照">{detail.configs?.length ? <pre style={{ margin: 0 }}>{JSON.stringify(detail.configs, null, 2)}</pre> : <Empty />}</Card>
      <Card title="状态时间窗口">{detail.state_windows?.length ? <pre style={{ margin: 0 }}>{JSON.stringify(detail.state_windows, null, 2)}</pre> : <Empty />}</Card>
    </Space>
  )
}
