import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { Login } from '../pages/Login'

const { loginMock } = vi.hoisted(() => ({
  loginMock: vi.fn().mockResolvedValue({ username: 'researcher1', role: 'researcher', id: 1, display_name: '研究员' }),
}))

vi.mock('../api/client', () => ({
  api: { login: vi.fn().mockResolvedValue({ user: { username: 'researcher1' }, token: 'tok' }) },
  extractError: (e: unknown) => String(e),
  TOKEN_KEY: 'workbench.token',
}))

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ login: loginMock, user: null, loading: false, logout: vi.fn() }),
  AuthProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}))

describe('Login page', () => {
  beforeEach(() => {
    localStorage.clear()
    loginMock.mockClear()
  })

  it('renders the login card', () => {
    const { container } = render(
      <MemoryRouter>
        <Login />
      </MemoryRouter>,
    )
    expect(container.textContent).toContain('AiiDA')
    // AntD 对 CJK 文本会插入空格（"登 录"），用去空格断言
    expect(container.textContent!.replace(/\s/g, '')).toContain('登录')
  })

  it('submit calls auth login with form values', async () => {
    const { container } = render(
      <MemoryRouter>
        <Login />
      </MemoryRouter>,
    )
    const form = container.querySelector('form')!
    fireEvent.submit(form)
    await waitFor(() => {
      expect(loginMock).toHaveBeenCalledWith('researcher1', 'pw-researcher1')
    })
  })
})
