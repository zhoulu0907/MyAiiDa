import { Card, Empty, Table, Tag } from 'antd'
import type { RendererProps } from './types'

function asNumberMatrix(raw: unknown): number[][] | null {
  if (!Array.isArray(raw)) return null
  const m = raw as unknown[]
  if (m.length === 0 || !Array.isArray(m[0])) return null
  return m.map((row) => (row as unknown[]).map((v) => Number(v)))
}

/** 把 attributes 中形如 ndarray 的数组（array|value|shape|dtype）或裸数组挑出。 */
function collectArrays(attrs: Record<string, unknown>): { name: string; matrix: number[][] }[] {
  const out: { name: string; matrix: number[][] }[] = []
  const arrays = (attrs.arrays ?? attrs.array ?? attrs) as Record<string, unknown>
  if (arrays && typeof arrays === 'object') {
    for (const [name, v] of Object.entries(arrays)) {
      const m = asNumberMatrix(v)
      if (m) out.push({ name, matrix: m })
    }
  }
  return out
}

/** ArrayData / Array 渲染器：每个数组以 AntD Table 展示。 */
export function ArrayRenderer({ node }: RendererProps) {
  const attrs = node.attributes ?? {}
  const arrs = collectArrays(attrs)

  if (arrs.length === 0) {
    return (
      <Card title="数组">
        <Empty description="未找到可渲染的数值数组" />
      </Card>
    )
  }

  return (
    <div>
      {arrs.map(({ name, matrix }) => {
        const nCols = matrix[0]?.length ?? 0
        const columns = Array.from({ length: nCols }, (_, c) => ({
          title: c === 0 ? name : `[${c - 1}]`,
          dataIndex: `c${c}`,
          key: `c${c}`,
        }))
        const dataSource = matrix.map((row, r) => {
          const obj: Record<string, number> = { key: r, c0: r }
          row.forEach((v, i) => {
            obj[`c${i + 1}`] = Number(v.toFixed(6))
          })
          return obj
        })
        return (
          <Card
            key={name}
            style={{ marginBottom: 12 }}
            title={<span>{name} <Tag>{matrix.length} × {nCols}</Tag></span>}
          >
            <Table size="small" pagination={false} columns={columns} dataSource={dataSource} scroll={{ x: true }} />
          </Card>
        )
      })}
    </div>
  )
}
