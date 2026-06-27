import { test, expect, type APIRequestContext, type Page } from '@playwright/test'

// 金丝雀 E2E：结构弛豫 → 能带计算 闭环（PRD §13 / 设计文档 §12 验收）
// UI 交互 + API 辅助：复杂表单通过 API 准备数据，UI 验证关键页面与流程。

const BASE = '/api/workbench'

async function loginToken(request: APIRequestContext, username = 'lead1'): Promise<string> {
  const res = await request.post(`${BASE}/auth/login`, { data: { username, password: 'pw-' + username } })
  return (await res.json()).token
}

async function login(page: Page, username = 'lead1'): Promise<void> {
  await page.goto('/login')
  await page.getByPlaceholder('用户名').fill(username)
  await page.getByPlaceholder('密码').fill('pw-' + username)
  await page.getByRole('button', { name: /登\s*录/ }).click()
  await expect(page).toHaveURL(/\/$/)
}

function cifContent(tag: string): string {
  return `# e2e-tag-${tag}
data_global
_cell_length_a 5.43
_cell_length_b 5.43
_cell_length_c 5.43
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
loop_
_atom_site_label
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
Si 0 0 0
`
}

async function importStructure(request: APIRequestContext, auth: string, tag: string): Promise<string> {
  const res = await request.post(`${BASE}/imports`, {
    headers: { Authorization: auth },
    multipart: {
      file: { name: `${tag}.cif`, mimeType: 'chemical/x-cif', buffer: Buffer.from(cifContent(tag)) },
      confirmed_type: 'StructureData',
    },
  })
  expect(res.ok()).toBeTruthy()
  const body = await res.json()
  // 去重时返回 reused_short_id；否则 short_id
  return body.short_id ?? body.reused_short_id
}

async function createProject(request: APIRequestContext, auth: string, name: string): Promise<string> {
  const res = await request.post(`${BASE}/projects`, { headers: { Authorization: auth }, data: { name, goal: '' } })
  return (await res.json()).short_id
}

test.describe('金丝雀闭环', () => {
  test('TC-E2E-01 登录并进入工作台', async ({ page }) => {
    await login(page, 'researcher1')
    await expect(page.getByText('我的工作台')).toBeVisible()
    await expect(page.getByText('近期活动')).toBeVisible()
  })

  test('TC-E2E-02 导入结构数据（识别为 StructureData）', async ({ request }) => {
    const token = await loginToken(request)
    const sid = await importStructure(request, `Bearer ${token}`, `imp-${Date.now()}`)
    expect(sid).toMatch(/^DAT-/)
  })

  test('TC-E2E-03 建项目→提交弛豫(3参扫描)→批次监控→运行详情', async ({ page, request }) => {
    const token = await loginToken(request)
    const auth = `Bearer ${token}`
    const tag = `e2e3-${Date.now()}`

    const projectShortId = await createProject(request, auth, '金丝雀-硅能带')
    const structureShortId = await importStructure(request, auth, tag)

    // 提交弛豫：3 组参数扫描
    const submit = await request.post(`${BASE}/experiments`, {
      headers: { Authorization: auth, 'Idempotency-Key': `e2e3-${tag}` },
      data: {
        template_id: 'relax',
        project_short_id: projectShortId,
        data_inputs: { structure: structureShortId },
        parameters: { scale: [0.95, 1.0, 1.05] },
      },
    })
    const batch = await submit.json()
    expect(batch.count).toBe(3)
    const batchShortId = batch.batch_short_id

    // UI：批次监控
    await login(page)
    await page.goto(`/experiments/${batchShortId}`)
    await expect(page.getByText(/批次监控/)).toBeVisible()
    await expect(page.getByText('已完成').first()).toBeVisible({ timeout: 15_000 })

    // UI：运行详情
    await page.goto(`/runs/${batch.runs[0].short_id}`)
    await expect(page.getByText(/时间线/)).toBeVisible()
  })

  test('TC-E2E-04 能带计算失败→诊断→克隆重跑', async ({ page, request }) => {
    const token = await loginToken(request)
    const auth = `Bearer ${token}`
    const tag = `e2e4-${Date.now()}`

    const projectShortId = await createProject(request, auth, '金丝雀-失败')
    const structureShortId = await importStructure(request, auth, tag)

    // 能带计算，fail=true → 失败
    const bandsRes = await request.post(`${BASE}/experiments`, {
      headers: { Authorization: auth, 'Idempotency-Key': `e2e4b-${tag}` },
      data: {
        template_id: 'bands',
        project_short_id: projectShortId,
        data_inputs: { relaxed_structure: structureShortId },
        parameters: { fail: true },
      },
    })
    const failedRun = (await bandsRes.json()).runs[0]
    expect(failedRun.exit_status).not.toBe(0)

    // UI：运行详情显示诊断卡
    await login(page)
    await page.goto(`/runs/${failedRun.short_id}`)
    await expect(page.getByText(/诊断卡/)).toBeVisible()
    await expect(page.getByText(/可能原因/)).toBeVisible()

    // API：克隆重跑（不 fail）→ 成功
    const clone = await request.post(`${BASE}/runs/${failedRun.short_id}/clone`, {
      headers: { Authorization: auth },
      data: { parameter_overrides: { fail: false } },
    })
    const cloned = await clone.json()
    expect(cloned.cloned_from).toBe(failedRun.short_id)
    expect(cloned.exit_status).toBe(0)
  })

  test('TC-E2E-05 判读与归档导出', async ({ request }) => {
    const token = await loginToken(request)
    const auth = `Bearer ${token}`

    const catalog = await request.get(`${BASE}/data/catalog`, { headers: { Authorization: auth } })
    const items = (await catalog.json()).items
    expect(items.length).toBeGreaterThan(0)
    const sid = items[0].short_id

    const judge = await request.put(`${BASE}/data/${sid}/judgement`, { headers: { Authorization: auth }, data: { status: '可用' } })
    expect((await judge.json()).judgement).toBe('可用')

    const plan = await request.post(`${BASE}/exports/archive/plan`, { headers: { Authorization: auth }, data: { data_short_ids: [sid] } })
    const planBody = await plan.json()
    expect(planBody.test_run).toBe(true)
    expect(planBody.node_count).toBeGreaterThan(0)
  })
})
