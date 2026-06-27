import { useEffect, useMemo, useState } from 'react'
import { Button, Card, Col, Form, Input, Row, Select, Spin, Steps, Typography, message } from 'antd'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api, extractError } from '../api/client'
import type { FormSchema, PreflightResult, ProjectSummary, Template, DataAsset } from '../api/types'

// GAP-P0-004：预检项（preflight 返回的 checks 扩展，types.ts 不动故本地定义）
interface PreflightCheck {
  code: string
  status: 'pass' | 'warn' | 'fail' | 'skip'
  message: string
}
type Preflight = PreflightResult & { checks?: PreflightCheck[]; can_submit?: boolean }

const CHECK_STATUS_TYPE: Record<string, 'success' | 'warning' | 'danger' | 'secondary'> = {
  pass: 'success',
  warn: 'warning',
  fail: 'danger',
  skip: 'secondary',
}
const CHECK_STATUS_LABEL: Record<string, string> = {
  pass: '通过',
  warn: '警告',
  fail: '不通过',
  skip: '跳过',
}

export function Designer() {
  const nav = useNavigate()
  const [params] = useSearchParams()
  const templateId = params.get('t') || 'relax'

  const [templates, setTemplates] = useState<Template[]>([])
  const [schema, setSchema] = useState<FormSchema | null>(null)
  const [projects, setProjects] = useState<ProjectSummary[]>([])
  const [assets, setAssets] = useState<DataAsset[]>([])
  const [codes, setCodes] = useState<{ name: string; plugin?: string | null; computer?: string | null }[]>([])
  const [computers, setComputers] = useState<{ name: string; hostname?: string }[]>([])
  const [preflight, setPreflight] = useState<Preflight | null>(null)
  const [loading, setLoading] = useState(true)
  const [form] = Form.useForm()
  const selectedCode = Form.useWatch('code', form)

  useEffect(() => {
    Promise.all([api.listTemplates(), api.listProjects(), api.dataCatalog()])
      .then(([t, p, d]) => {
        setTemplates(t.items)
        setProjects(p.items)
        setAssets(d.items)
      })
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    api.formSchema(templateId).then(setSchema)
    setPreflight(null)
  }, [templateId])

  // GAP-P0-004：加载与模板兼容的 Code；选择 Code 后加载兼容 Computer
  useEffect(() => {
    api.compatibleCodes(templateId).then((r) => setCodes(r.items as { name: string; plugin?: string | null; computer?: string | null }[]))
  }, [templateId])

  useEffect(() => {
    api.compatibleComputers(selectedCode as string | undefined).then((r) => setComputers(r.items as { name: string; hostname?: string }[]))
  }, [selectedCode])

  const dataPorts = useMemo(() => (schema?.fields || []).filter((f) => f.widget === 'data-asset'), [schema])
  const paramField = useMemo(() => (schema?.fields || []).find((f) => f.widget === 'form'), [schema])

  async function doPreflight(values: Record<string, unknown>) {
    try {
      const payload = buildPayload(values)
      const r = (await api.preflight(payload)) as Preflight
      setPreflight(r)
      if (r.can_submit === false) message.warning(r.summary)
      else message.success(r.summary)
    } catch (e) {
      message.error(extractError(e))
    }
  }

  function buildPayload(values: Record<string, unknown>) {
    const data_inputs: Record<string, string> = {}
    for (const port of dataPorts) {
      const v = values[port.name]
      if (v) data_inputs[port.name] = v as string
    }
    const parameters: Record<string, unknown> = {}
    if (paramField?.fields) {
      for (const f of paramField.fields) {
        const raw = values[`${paramField.name}.${f.name}`]
        if (raw === undefined || raw === '') continue
        // 支持"列表扫描"：用逗号分隔 → 数组
        if (typeof raw === 'string' && raw.includes(',')) {
          parameters[f.name] = raw.split(',').map((s) => (f.type === 'float' || f.type === 'int' ? Number(s.trim()) : s.trim() === 'true' ? true : s.trim()))
        } else {
          parameters[f.name] = f.type === 'float' || f.type === 'int' ? Number(raw) : raw
        }
      }
    }
    return {
      template_id: templateId,
      project_short_id: values.project as string,
      data_inputs,
      parameters,
      code_short_id: (values.code as string) || undefined,
      computer_short_id: (values.computer as string) || undefined,
      queue: (values.queue as string) || undefined,
    }
  }

  async function doSubmit(values: Record<string, unknown>) {
    try {
      const payload = buildPayload(values)
      const r = await api.submitExperiment(payload, `submit-${Date.now()}`)
      message.success(`已提交，生成 ${r.count} 个运行`)
      nav(`/experiments/${r.batch_short_id}`)
    } catch (e) {
      message.error(extractError(e))
    }
  }

  if (loading) return <Spin />

  return (
    <div>
      <Typography.Title level={3}>无代码实验设计器</Typography.Title>
      <Row gutter={16}>
        <Col span={6}>
          <Card title="流程步骤" size="small">
            <Steps direction="vertical" size="small" current={1} items={[{ title: '选择方案' }, { title: '配置输入' }, { title: '预检' }, { title: '提交' }]} />
            <Select
              style={{ width: '100%', marginTop: 16 }}
              value={templateId}
              onChange={(v) => nav(`/experiments/new?t=${v}`)}
              options={templates.map((t) => ({ value: t.id, label: t.name }))}
            />
          </Card>
        </Col>
        <Col span={12}>
          <Card title="当前步骤配置">
            <Form form={form} layout="vertical" onFinish={doSubmit}>
              <Form.Item name="project" label="所属项目" rules={[{ required: true }]}>
                <Select options={projects.map((p) => ({ value: p.short_id, label: `${p.name} (${p.short_id})` }))} placeholder="选择项目" />
              </Form.Item>
              {dataPorts.map((port) => (
                <Form.Item key={port.name} name={port.name} label={port.label} rules={[{ required: port.required }]}>
                  <Select
                    showSearch
                    optionFilterProp="label"
                    placeholder="选择数据资产（无需 UUID）"
                    options={assets.map((a) => ({ value: a.short_id, label: `${a.name} (${a.short_id})` }))}
                  />
                </Form.Item>
              ))}
              {paramField?.fields?.map((f) => (
                <Form.Item key={f.name} name={`${paramField.name}.${f.name}`} label={`${f.name}${f.unit ? ` (${f.unit})` : ''}`} extra={f.help}>
                  <Input placeholder={`单值或逗号分隔列表以扫描（如 0.95,1.0,1.05）`} />
                </Form.Item>
              ))}
              <Form.Item name="code" label="计算软件" extra="dev 环境无真实 Code，可留空（内置 calcfunction）">
                <Select
                  showSearch
                  optionFilterProp="label"
                  allowClear
                  placeholder="选择 Code（与方案兼容）"
                  options={codes.map((c) => ({ value: c.name, label: c.plugin ? `${c.name} · ${c.plugin}` : c.name }))}
                />
              </Form.Item>
              <Form.Item name="computer" label="计算资源" extra="选择 Code 后过滤可用 Computer">
                <Select
                  showSearch
                  optionFilterProp="label"
                  allowClear
                  placeholder="选择 Computer"
                  options={computers.map((c) => ({ value: c.name, label: c.hostname ? `${c.name} (${c.hostname})` : c.name }))}
                />
              </Form.Item>
              <Form.Item name="queue" label="队列">
                <Input placeholder="可选，如：short" />
              </Form.Item>
              <Form.Item>
                <Button style={{ marginRight: 8 }} onClick={() => form.validateFields().then(doPreflight)}>
                  预检
                </Button>
                <Button type="primary" htmlType="submit">
                  提交实验
                </Button>
              </Form.Item>
            </Form>
          </Card>
        </Col>
        <Col span={6}>
          <Card title="完整性与资源预估" size="small">
            {preflight ? (
              <>
                <p>预计运行数：<strong>{preflight.estimated_runs}</strong></p>
                <p>资源成本：{preflight.cost}</p>
                <p>扫描组合：</p>
                <ul>{preflight.matrix.slice(0, 10).map((m, i) => (<li key={i}>{JSON.stringify(m)}</li>))}</ul>
                {preflight.has_cache_hit && preflight.equivalent_runs && preflight.equivalent_runs.length > 0 && (
                  <div style={{ marginTop: 12, padding: 8, background: '#e6f4ff', borderRadius: 4 }}>
                    <Typography.Text strong>♻ 存在可复用的等价计算（{preflight.equivalent_runs.length}）</Typography.Text>
                    <ul>
                      {preflight.equivalent_runs.slice(0, 5).map((r, i) => (
                        <li key={i}>{r.run_short_id} · 判读 {r.judgement} · 质量 {r.quality}</li>
                      ))}
                    </ul>
                    <Typography.Text type="secondary">可选择"复用已有结果"或"仍然重新计算"</Typography.Text>
                  </div>
                )}
                {preflight.checks && preflight.checks.length > 0 && (
                  <div style={{ marginTop: 12 }}>
                    <Typography.Text strong>预检项</Typography.Text>
                    <ul style={{ paddingLeft: 18, marginTop: 8 }}>
                      {preflight.checks.map((c) => (
                        <li key={c.code} style={{ marginBottom: 4 }}>
                          <Typography.Text type={CHECK_STATUS_TYPE[c.status] ?? 'secondary'}>{CHECK_STATUS_LABEL[c.status] ?? c.status}</Typography.Text>{' '}
                          <Typography.Text>{c.code}</Typography.Text>
                          <Typography.Text type="secondary"> — {c.message}</Typography.Text>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </>
            ) : (
              <Typography.Text type="secondary">填写参数后点击"预检"查看矩阵与成本预估</Typography.Text>
            )}
          </Card>
        </Col>
      </Row>
    </div>
  )
}
