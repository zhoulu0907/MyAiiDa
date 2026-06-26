import '@testing-library/jest-dom'
import { vi } from 'vitest'

// jsdom 缺失 API 补齐（antd ResponsiveObserver 等依赖）
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: vi.fn().mockImplementation((query) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })),
})

class MockResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver = MockResizeObserver as unknown as typeof ResizeObserver

// G6 依赖 canvas，jsdom 环境下 mock 掉
vi.mock('@antv/g6', () => ({
  Graph: class MockGraph {
    constructor() {}
    render() {}
    destroy() {}
    setItemState() {}
    fitView() {}
    setData() {}
  },
}))
