import { test, expect, type APIResponse } from '@playwright/test'

const API = 'http://127.0.0.1:8000/api/provenance'
const HEADERS = { 'X-User-Id': 'e2e', 'X-Role': 'researcher' }
const TASK_ID = 'cal_20260106_000'

interface GraphNodeE2E {
  id: string
  node_type?: string
  exec_type?: string
  artifact_type?: string
}

async function graphNodes(request: import('@playwright/test').APIRequestContext, taskId: string): Promise<GraphNodeE2E[]> {
  const resp: APIResponse = await request.get(`${API}/tasks/${taskId}/graph`, { headers: HEADERS })
  const body = (await resp.json()) as { nodes: GraphNodeE2E[] }
  return body.nodes
}

// 模块联动 E2E：任务追溯 → 实验详情 → 返回任务 → 数据产物 → 上下游追溯
test('联动链：任务 → 实验 → 返回任务 → 产物 → 上下游', async ({ page, request }) => {
  // 取真实数据 id（experiment 节点 + 任意产物）
  const nodes = await graphNodes(request, TASK_ID)
  const expNode = nodes.find((n) => n.node_type === 'node' && n.exec_type === 'experiment')
  const reportArt = nodes.find((n) => n.node_type === 'artifact')
  expect(expNode, `${TASK_ID} 应包含 experiment 类型执行节点`).toBeTruthy()
  expect(reportArt, `${TASK_ID} 应包含数据产物`).toBeTruthy()
  const expId = `exp_${expNode!.id}`

  // ① 任务追溯页
  await page.goto(`/task/${TASK_ID}`)
  await expect(page.getByText(/量子链路标定-20260106-000/)).toBeVisible({ timeout: 15000 })
  await expect(page.getByText('执行节点').first()).toBeVisible()
  const expLink = page.getByRole('button', { name: '查看实验详情 →' }).first()
  await expect(expLink, 'experiment 节点应有进入实验详情的联动入口').toBeVisible()

  // ② 点击进入实验详情
  await expLink.click()
  await expect(page).toHaveURL(new RegExp(`/experiment/${expId}`))
  await expect(page.getByText('实验元信息')).toBeVisible()
  await expect(page.getByText(expId)).toBeVisible()
  // 实验详情应显示归属任务（联动关系）
  await expect(page.getByText('所属任务').locator('..').getByText(TASK_ID)).toBeVisible()

  // ③ 返回任务
  await page.getByRole('link', { name: new RegExp(`返回任务 ${TASK_ID}`) }).click()
  await expect(page).toHaveURL(new RegExp(`/task/${TASK_ID}`))

  // ④ 进入数据产物详情
  await page.goto(`/artifact/${reportArt!.id}`)
  await expect(page.getByText('基本信息')).toBeVisible()
  await expect(page.getByText(reportArt!.id)).toBeVisible()
  // ⑤ 上下游追溯（产物应有上游来源）
  await expect(page.getByText('生成来源（上游')).toBeVisible()
  const upstreamRows = await page.locator('.ant-table-tbody tr').count()
  expect(upstreamRows, '上游应有追溯节点（体现数据从何而来）').toBeGreaterThan(0)
})

// 图谱页支持任意起点类型查询（修复：task 起点不再返回空）
test('图谱页按 task 起点查询返回完整任务图', async ({ page }) => {
  await page.goto('/graph')
  // 选起点类型 = task
  await page.locator('.ant-select-selector').first().click()
  await page.locator('.ant-select-item[title="task"]').click()
  await page.getByPlaceholder('起点对象 ID').fill('cal_20260106_000')
  await page.getByRole('button', { name: /查\s*询/ }).click()
  // 查询后空提示消失 ⇒ 图谱已渲染数据
  await expect(page.getByText('请输入起点对象 ID 并点击查询')).toBeHidden({ timeout: 15000 })
})

// 实验/产物详情页输入 task id 时，引导到任务页（id 类型不匹配的友好处理）
test('实验/产物页输入 task id 时引导到任务页', async ({ page }) => {
  await page.goto('/experiment/cal_20260106_000')
  await expect(page.getByText(/看起来是任务 ID/)).toBeVisible({ timeout: 10000 })
  await expect(page.getByRole('link', { name: /前往任务追溯页查看其包含的实验/ })).toBeVisible()

  await page.goto('/artifact/cal_20260106_000')
  await expect(page.getByText(/看起来是任务 ID/)).toBeVisible({ timeout: 10000 })
  await expect(page.getByRole('link', { name: /前往任务追溯页查看其包含的数据产物/ })).toBeVisible()
})
