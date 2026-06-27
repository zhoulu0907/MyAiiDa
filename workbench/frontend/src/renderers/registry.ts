import type { ComponentType } from 'react'
import type { RendererProps } from './types'
import { classNameOf } from './types'
import { StructureRenderer } from './StructureRenderer'
import { BandsRenderer } from './BandsRenderer'
import { ArrayRenderer } from './ArrayRenderer'
import { XyRenderer } from './XyRenderer'
import { SinglefileRenderer } from './SinglefileRenderer'
import { FolderRenderer } from './FolderRenderer'
import { GenericRenderer } from './GenericRenderer'

const REGISTRY: Record<string, ComponentType<RendererProps>> = {
  StructureData: StructureRenderer,
  BandsData: BandsRenderer,
  ArrayData: ArrayRenderer,
  XyData: XyRenderer,
  SinglefileData: SinglefileRenderer,
  FolderData: FolderRenderer,
}

/** 按 aiida node_type 末段类名匹配渲染器，未匹配返回 GenericRenderer。 */
export function getRenderer(nodeType: string): ComponentType<RendererProps> {
  return REGISTRY[classNameOf(nodeType)] ?? GenericRenderer
}
