import { test, expect } from '@playwright/test'

const API = 'http://127.0.0.1:8000/api/provenance'
const headers = { 'Content-Type': 'application/json', 'X-User-Id': 'e2e', 'X-Role': 'researcher' }

test.beforeAll(async ({ request }) => {
  // 准备：通过事件接入 API 建立一个含失败节点的任务
  await request.post(`${API}/events`, {
    headers,
    data: [
      {
        event_id: 'pw_task',
        event_type: 'TASK_CREATED',
        source_system: 'e2e',
        event_time: '2026-06-26T10:00:00Z',
        task_id: 'PW_T',
        payload: { task_name: 'Playwright追溯任务', task_type: 'calibration', owner_id: 'u' },
      },
      {
        event_id: 'pw_phase',
        event_type: 'PHASE_STARTED',
        source_system: 'e2e',
        event_time: '2026-06-26T10:00:00Z',
        task_id: 'PW_T',
        phase_id: 'PW_P',
        payload: { phase_name: '标定阶段', phase_order: 1 },
      },
      {
        event_id: 'pw_node_ok',
        event_type: 'NODE_FINISHED',
        source_system: 'e2e',
        event_time: '2026-06-26T10:00:00Z',
        task_id: 'PW_T',
        phase_id: 'PW_P',
        node_id: 'PW_N_OK',
        payload: {
          status: 'success',
          outputs: [
            {
              artifact_id: 'PW_OUT',
              artifact_name: 'result.csv',
              artifact_type: 'processed_data',
              storage_type: 'object',
              storage_uri: 's3://r',
            },
          ],
        },
      },
      {
        event_id: 'pw_node_bad',
        event_type: 'NODE_FAILED',
        source_system: 'e2e',
        event_time: '2026-06-26T10:00:00Z',
        task_id: 'PW_T',
        phase_id: 'PW_P',
        node_id: 'PW_N_BAD',
        payload: { error_code: 'TIMEOUT', error_message: '处理超时' },
      },
    ],
  })
})

test('任务追溯页渲染真实后端数据并高亮失败节点', async ({ page }) => {
  await page.goto('/task/PW_T')
  await expect(page.getByText(/Playwright追溯任务/)).toBeVisible({ timeout: 20000 })
  await expect(page.getByText('异常节点 (1)')).toBeVisible()
  await expect(page.getByText('处理超时')).toBeVisible()
})

test('数据产物详情页与上下游', async ({ page }) => {
  await page.goto('/artifact/PW_OUT')
  await expect(page.getByText('result.csv')).toBeVisible({ timeout: 20000 })
})

test('复现包页面可生成', async ({ page, request }) => {
  await page.goto('/reproducibility')
  await page.getByPlaceholder('例如 t').fill('PW_T')
  await page.getByRole('button', { name: /生成复现包/ }).click()
  await expect(page.getByText(/大文件仅保存引用/)).toBeVisible({ timeout: 15000 })
})
