import { useEffect, useRef } from 'react'
import { Graph } from '@antv/g6'
import type { Graph as GraphData } from '../api/client'

const TYPE_COLOR: Record<string, string> = {
  task: '#1677ff',
  phase: '#52c41a',
  node: '#fa8c16',
  experiment: '#722ed1',
  artifact: '#13c2c2',
  parameter: '#eb2f96',
  config: '#faad14',
  state_window: '#f5222d',
}

interface Props {
  data: GraphData
  height?: number
}

export default function GraphView({ data, height = 480 }: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const graphRef = useRef<Graph | null>(null)

  useEffect(() => {
    const container = containerRef.current
    if (!container || data.nodes.length === 0) return

    const graph = new Graph({
      container,
      autoFit: 'view',
      data: {
        nodes: data.nodes.map((n) => ({
          id: n.id,
          style: {
            fill: n.status === 'failed' ? '#f5222d' : (TYPE_COLOR[n.node_type ?? ''] ?? '#999'),
          },
          data: n,
        })),
        edges: data.edges.map((e, i) => ({
          id: `e-${i}`,
          source: (e.source_id ?? e.source) as string,
          target: (e.target_id ?? e.target) as string,
        })),
      },
      layout: { type: 'dagre', rankdir: 'LR' },
      node: {
        style: { size: 28, labelText: (d: { id?: string }) => d.id, labelPlacement: 'bottom' },
      },
      edge: { style: { endArrow: true } },
      behaviors: ['drag-canvas', 'zoom-canvas', 'drag-element'],
    })
    graphRef.current = graph
    graph.render()

    return () => {
      graph.destroy()
      graphRef.current = null
    }
  }, [data])

  return <div ref={containerRef} style={{ height, border: '1px solid #f0f0f0', borderRadius: 8 }} />
}
