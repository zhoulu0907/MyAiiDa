import { Card, Empty, Typography } from 'antd'
import type { RendererProps } from './types'

type Band = number[]

function asBands(raw: unknown): Band[] {
  return Array.isArray(raw) ? (raw as Band[]).filter((b) => Array.isArray(b)) : []
}

function asNumberArray(raw: unknown): number[] {
  return Array.isArray(raw) ? (raw as unknown[]).map((v) => Number(v)).filter((v) => Number.isFinite(v)) : []
}

const W = 480
const H = 240
const PAD = 28

/** 多条能带折线 SVG。 */
function BandsSvg({ bands, kpoints }: { bands: Band[]; kpoints: number[] }) {
  if (bands.length === 0) {
    return <Empty description="缺少能带数据（attributes.bands）" />
  }
  const nK = kpoints.length > 0 ? kpoints.length : Math.max(...bands.map((b) => b.length))
  const xs = kpoints.length > 0 ? kpoints : Array.from({ length: nK }, (_, i) => i)
  const allE = bands.flat()
  let eMin = Math.min(...allE)
  let eMax = Math.max(...allE)
  if (eMin === eMax) {
    eMin -= 1
    eMax += 1
  }
  const xMin = Math.min(...xs)
  const xMax = Math.max(...xs)
  const sx = (x: number) => PAD + ((x - xMin) / (xMax - xMin || 1)) * (W - 2 * PAD)
  const sy = (e: number) => H - PAD - ((e - eMin) / (eMax - eMin || 1)) * (H - 2 * PAD)

  const colors = ['#1677ff', '#52c41a', '#fa8c16', '#eb2f96', '#722ed1', '#13c2c2']

  return (
    <svg width={W} height={H} style={{ maxWidth: '100%' }}>
      <line x1={PAD} y1={H - PAD} x2={W - PAD} y2={H - PAD} stroke="#999" />
      <line x1={PAD} y1={PAD} x2={PAD} y2={H - PAD} stroke="#999" />
      <text x={4} y={PAD} fontSize={10} fill="#666">E</text>
      <text x={W - PAD - 6} y={H - 8} fontSize={10} fill="#666">k</text>
      {bands.map((band, bi) => {
        const pts = band.map((e, i) => `${sx(xs[i] ?? i)},${sy(e)}`).join(' ')
        return <polyline key={bi} points={pts} fill="none" stroke={colors[bi % colors.length]} strokeWidth={1} />
      })}
    </svg>
  )
}

/** BandsData 渲染器：能带折线。 */
export function BandsRenderer({ node }: RendererProps) {
  const attrs = node.attributes ?? {}
  const bands = asBands(attrs.bands)
  const kpoints = asNumberArray(attrs.kpoints ?? attrs.kpoints_distances)

  return (
    <Card title="能带结构">
      <Typography.Paragraph type="secondary" style={{ marginBottom: 8 }}>
        能带数：{bands.length}；k 点数：{kpoints.length || (bands[0]?.length ?? 0)}
      </Typography.Paragraph>
      <BandsSvg bands={bands} kpoints={kpoints} />
    </Card>
  )
}
