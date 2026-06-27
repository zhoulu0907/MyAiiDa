import { Card, Empty, Typography } from 'antd'
import type { RendererProps } from './types'

function asNumberArray(raw: unknown): number[] {
  return Array.isArray(raw) ? (raw as unknown[]).map((v) => Number(v)).filter((v) => Number.isFinite(v)) : []
}

const W = 480
const H = 240
const PAD = 28

function XySvg({ xs, ys }: { xs: number[]; ys: number[] }) {
  const n = Math.min(xs.length, ys.length)
  if (n === 0) return <Empty description="缺少 X/Y 数据" />
  const xMin = Math.min(...xs)
  const xMax = Math.max(...xs)
  const yMin = Math.min(...ys)
  const yMax = Math.max(...ys)
  const sx = (x: number) => PAD + ((x - xMin) / (xMax - xMin || 1)) * (W - 2 * PAD)
  const sy = (y: number) => H - PAD - ((y - yMin) / (yMax - yMin || 1)) * (H - 2 * PAD)
  const pts = Array.from({ length: n }, (_, i) => `${sx(xs[i])},${sy(ys[i])}`).join(' ')
  return (
    <svg width={W} height={H} style={{ maxWidth: '100%' }}>
      <line x1={PAD} y1={H - PAD} x2={W - PAD} y2={H - PAD} stroke="#999" />
      <line x1={PAD} y1={PAD} x2={PAD} y2={H - PAD} stroke="#999" />
      <polyline points={pts} fill="none" stroke="#1677ff" strokeWidth={1.5} />
    </svg>
  )
}

/** XyData 渲染器：X-Y 曲线。 */
export function XyRenderer({ node }: RendererProps) {
  const attrs = node.attributes ?? {}
  const xs = asNumberArray(attrs.x ?? attrs.x_values)
  const ys = asNumberArray(attrs.y ?? attrs.y_values)

  return (
    <Card title="X-Y 曲线">
      <Typography.Paragraph type="secondary" style={{ marginBottom: 8 }}>
        点数：{Math.min(xs.length, ys.length)}
      </Typography.Paragraph>
      <XySvg xs={xs} ys={ys} />
    </Card>
  )
}
