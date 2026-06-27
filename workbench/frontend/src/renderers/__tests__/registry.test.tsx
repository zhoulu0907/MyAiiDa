import { describe, it, expect } from 'vitest'
import { render } from '@testing-library/react'
import { getRenderer } from '../registry'
import type { RendererProps } from '../types'
import { StructureRenderer } from '../StructureRenderer'
import { BandsRenderer } from '../BandsRenderer'
import { GenericRenderer } from '../GenericRenderer'

describe('renderer registry', () => {
  it('maps StructureData node_type to StructureRenderer', () => {
    expect(getRenderer('data.structure.StructureData.')).toBe(StructureRenderer)
  })

  it('maps BandsData node_type to BandsRenderer', () => {
    expect(getRenderer('data.array.bands.BandsData.')).toBe(BandsRenderer)
  })

  it('falls back to GenericRenderer for unknown node types', () => {
    expect(getRenderer('data.foo.BarData.')).toBe(GenericRenderer)
  })

  it('renders GenericRenderer showing node_type and attributes', () => {
    const Comp = getRenderer('data.foo.BarData.') as React.ComponentType<RendererProps>
    const { container } = render(<Comp node={{ node_type: 'data.foo.BarData.', attributes: { x: 1 } }} />)
    const text = container.textContent ?? ''
    expect(text.replace(/\s/g, '')).toContain('BarData')
    expect(text).toContain('x')
    expect(text).toContain('1')
  })
})
