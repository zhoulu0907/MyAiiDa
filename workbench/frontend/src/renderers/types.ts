import type React from 'react'

/** 渲染器统一入参。attributes 形如 ndarray.to_list() 后的嵌套数组/对象，可选。 */
export type RendererProps = {
  node: {
    node_type: string
    attributes?: Record<string, unknown>
    label?: string
  }
  shortId?: string
}

/** 从 aiida node_type（如 "data.structure.StructureData."）抽取末段类名。 */
export function classNameOf(nodeType: string): string {
  const parts = nodeType.split('.').filter(Boolean)
  return parts[parts.length - 1] ?? nodeType
}
