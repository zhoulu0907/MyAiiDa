import { Card, Descriptions, Empty, Table, Tag, Typography } from 'antd'
import type { RendererProps } from './types'

type Site = {
  position?: [number, number, number] | number[]
  kind_name?: string
  symbol?: string
  name?: string
}

type Kind = {
  name?: string
  symbol?: string
  mass?: number
  weights?: number[]
}

function asSites(raw: unknown): Site[] {
  return Array.isArray(raw) ? (raw as Site[]) : []
}

function asCell(raw: unknown): number[][] | null {
  if (!Array.isArray(raw)) return null
  const m = raw as unknown[]
  if (m.length !== 3) return null
  return m.map((row) => (Array.isArray(row) ? (row as number[]) : []))
}

function fmtCell(cell: number[][] | null): string {
  if (!cell) return '-'
  return cell.map((row) => row.map((v) => Number(v).toFixed(4)).join(', ')).join(' | ')
}

/** StructureData 渲染器：晶胞 + 位点表。 */
export function StructureRenderer({ node }: RendererProps) {
  const attrs = node.attributes ?? {}
  const sites = asSites(attrs.sites ?? attrs.kinds)
  const cell = asCell(attrs.cell)
  const pbc = Array.isArray(attrs.pbc) ? (attrs.pbc as boolean[]) : []

  if (sites.length === 0 && !cell) {
    return (
      <Card title="晶体结构">
        <Empty description="未提供结构数据（cell / sites）" />
      </Card>
    )
  }

  const siteCols = [
    { title: '#', dataIndex: 'idx', key: 'idx', width: 48 },
    { title: '种类', dataIndex: 'kind', key: 'kind' },
    { title: '位置 (x, y, z)', dataIndex: 'pos', key: 'pos' },
  ]
  const siteRows = sites.map((s, i) => ({
    key: i,
    idx: i,
    kind: s.kind_name ?? s.symbol ?? s.name ?? '-',
    pos: Array.isArray(s.position) ? s.position.map((v) => Number(v).toFixed(4)).join(', ') : '-',
  }))

  return (
    <Card title="晶体结构">
      <Descriptions column={1} size="small" bordered>
        <Descriptions.Item label="晶胞 (a | b | c)">
          <Typography.Text code>{fmtCell(cell)}</Typography.Text>
        </Descriptions.Item>
        <Descriptions.Item label="周期性 (pbc)">
          {pbc.map((p, i) => (
            <Tag key={i} color={p ? 'green' : 'default'}>
              {['a', 'b', 'c'][i] ?? i}: {p ? '是' : '否'}
            </Tag>
          ))}
        </Descriptions.Item>
        <Descriptions.Item label="位点数">{sites.length}</Descriptions.Item>
      </Descriptions>
      {siteRows.length > 0 && (
        <Table
          style={{ marginTop: 12 }}
          size="small"
          pagination={false}
          columns={siteCols}
          dataSource={siteRows}
        />
      )}
    </Card>
  )
}
