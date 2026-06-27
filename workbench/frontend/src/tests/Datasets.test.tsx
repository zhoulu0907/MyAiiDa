import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { Datasets } from '../pages/Datasets'

const { listMock, createMock, catalogMock } = vi.hoisted(() => ({
  listMock: vi.fn(),
  createMock: vi.fn(),
  catalogMock: vi.fn(),
}))

vi.mock('../api/datasets', () => ({
  datasetsApi: {
    list: listMock,
    create: createMock,
    release: vi.fn().mockResolvedValue({
      dataset_short_id: 'ds1',
      version: 'v1',
      member_uuids: ['u1', 'u2'],
      member_hashes: { a: 'h1', b: 'h2' },
      created_by: 'researcher1',
    }),
    catalog: catalogMock,
  },
}))

// extractError 从 ../api/client 导入（仅 import，未修改该文件）
vi.mock('../api/client', () => ({
  extractError: (e: unknown) => String(e),
}))

describe('Datasets page', () => {
  beforeEach(() => {
    listMock.mockClear()
    createMock.mockClear()
    catalogMock.mockClear()
    listMock.mockResolvedValue({
      items: [
        { short_id: 'ds-abc', name: '基准数据集', purpose: 'benchmark', quality_gate: 'passed', members: 3, type: 'curated' },
      ],
      count: 1,
    })
    createMock.mockResolvedValue({ short_id: 'ds-new', name: '新数据集', members: 0 })
    catalogMock.mockResolvedValue({ items: [], next_cursor: null, count: 0 })
  })

  it('renders the page title and dataset rows', async () => {
    const { container } = render(
      <MemoryRouter>
        <Datasets />
      </MemoryRouter>,
    )
    // AntD 对 CJK 文本会插入空格，去空格断言
    expect(container.textContent!.replace(/\s/g, '')).toContain('数据集')
    await waitFor(() => {
      expect(listMock).toHaveBeenCalled()
    })
    // 列表返回的 name 应当出现
    await waitFor(() => {
      expect(container.textContent!.replace(/\s/g, '')).toContain('基准数据集')
    })
  })

  it('calls datasetsApi.create when the create form is submitted', async () => {
    const { container } = render(
      <MemoryRouter>
        <Datasets />
      </MemoryRouter>,
    )
    // 打开新建 Modal（去空格匹配 CJK 文本）
    const openBtn = Array.from(container.querySelectorAll('button')).find((b) =>
      (b.textContent ?? '').replace(/\s/g, '').includes('新建数据集'),
    )!
    fireEvent.click(openBtn)

    // AntD Modal 通过 portal 渲染到 document.body，从 body 中查找 form
    const form = await waitFor(() => document.body.querySelector('form') as HTMLFormElement)
    const nameInput = form.querySelector('input')!
    fireEvent.change(nameInput, { target: { value: '新数据集' } })
    fireEvent.submit(form)

    await waitFor(() => {
      expect(createMock).toHaveBeenCalledWith(
        expect.objectContaining({ name: '新数据集', member_short_ids: [] }),
      )
    })
  })
})
