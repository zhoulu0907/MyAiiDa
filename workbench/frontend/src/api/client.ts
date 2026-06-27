import axios, { AxiosError } from 'axios'
import type {
  BatchSubmitResult,
  BatchSummary,
  DataAsset,
  FormSchema,
  LoginResponse,
  Paginated,
  PreflightResult,
  ProjectSummary,
  RunDetail,
  Template,
  User,
} from './types'

export const TOKEN_KEY = 'workbench.token'

const http = axios.create({ baseURL: '/api/workbench' })

http.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

http.interceptors.response.use(
  (r) => r,
  (err: AxiosError<{ detail?: { code: string; message: string } }>) => {
    if (err.response?.status === 401) {
      // token 失效/缺失：清除并跳登录（避免 SPA 直接访问受保护页面时空转显示"资源不存在"）
      localStorage.removeItem(TOKEN_KEY)
      if (!location.pathname.startsWith('/login')) {
        location.href = '/login?redirect=' + encodeURIComponent(location.pathname + location.search)
      }
    }
    return Promise.reject(err)
  },
)

export function extractError(err: unknown): string {
  const e = err as AxiosError<{ detail?: { code: string; message: string } }>
  return e.response?.data?.detail?.message ?? e.message ?? '请求失败'
}

// ---- 认证 ----
export const api = {
  async runtimeStatus(): Promise<{ status: string; storage_ok: boolean; broker: string | null }> {
    // GAP-P0-001：探测不抛（validateStatus 全接受），网络错误返回 degraded
    const { data } = await http.get('/runtime/status', { validateStatus: () => true }).catch(() => ({ data: { status: 'unreachable', storage_ok: false, broker: null } }))
    return data
  },
  async login(username: string, password: string): Promise<LoginResponse> {
    const { data } = await http.post<LoginResponse>('/auth/login', { username, password })
    localStorage.setItem(TOKEN_KEY, data.token)
    return data
  },
  async me(): Promise<User> {
    const { data } = await http.get<User>('/me')
    return data
  },

  // ---- 工作台 ----
  async workbenchSummary(): Promise<Record<string, unknown>> {
    const { data } = await http.get('/workbench/summary')
    return data
  },

  // ---- 项目 ----
  async listProjects(): Promise<{ items: ProjectSummary[]; count: number }> {
    const { data } = await http.get('/projects')
    return data
  },
  async createProject(name: string, goal: string): Promise<ProjectSummary> {
    const { data } = await http.post('/projects', { name, goal })
    return data
  },
  async projectDashboard(short_id: string): Promise<{
    short_id: string
    name: string
    goal: string
    status_counts: Record<string, number>
    judgement_board: Record<string, number>
    runs: { short_id: string; name: string; status: string; judgement: string; pk: number }[]
    members: { user_id: number; role: string }[]
    activity: { action: string; actor: string; at: string; reason: string }[]
  }> {
    const { data } = await http.get(`/projects/${short_id}`)
    return data
  },

  // ---- 方案 ----
  async listTemplates(): Promise<{ items: Template[]; count: number }> {
    const { data } = await http.get('/templates')
    return data
  },
  async formSchema(id: string): Promise<FormSchema> {
    const { data } = await http.get(`/templates/${id}/form-schema`)
    return data
  },

  // ---- 实验 ----
  async preflight(payload: {
    template_id: string
    project_short_id: string
    data_inputs: Record<string, string>
    parameters: Record<string, unknown>
  }): Promise<PreflightResult> {
    const { data } = await http.post<PreflightResult>('/experiments/preflight', payload)
    return data
  },
  async submitExperiment(
    payload: { template_id: string; project_short_id: string; data_inputs: Record<string, string>; parameters: Record<string, unknown> },
    idempotencyKey?: string,
  ): Promise<BatchSubmitResult> {
    const headers = idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined
    const { data } = await http.post<BatchSubmitResult>('/experiments', payload, { headers })
    return data
  },

  // ---- 批次/运行 ----
  async batchSummary(exp: string): Promise<BatchSummary> {
    const { data } = await http.get(`/batches/${exp}`)
    return data
  },
  async batchRuns(exp: string): Promise<Paginated<Record<string, unknown>>> {
    const { data } = await http.get(`/batches/${exp}/runs`)
    return data
  },
  async runDetail(run: string): Promise<RunDetail> {
    const { data } = await http.get(`/runs/${run}`)
    return data
  },
  async cloneRun(run: string, parameter_overrides: Record<string, unknown>): Promise<Record<string, unknown>> {
    const { data } = await http.post(`/runs/${run}/clone`, { parameter_overrides })
    return data
  },
  async controlRun(run: string, action: string): Promise<Record<string, unknown>> {
    const { data } = await http.post(`/runs/${run}/control`, { action })
    return data
  },

  // ---- 数据 ----
  async dataCatalog(cursor?: string, limit = 50): Promise<Paginated<DataAsset>> {
    const { data } = await http.get<Paginated<DataAsset>>('/data/catalog', { params: { cursor, limit } })
    return data
  },
  async dataDetail(shortId: string): Promise<DataAsset & Record<string, unknown>> {
    const { data } = await http.get(`/data/${shortId}`)
    return data
  },
  async setJudgement(shortId: string, status: string): Promise<unknown> {
    const { data } = await http.put(`/data/${shortId}/judgement`, { status })
    return data
  },
  async lineage(shortId: string): Promise<{ causal_chain: string[]; incoming: { label: string; type: string; link_text?: string; node: { short_id: string } }[]; outgoing: { label: string; type: string; link_text?: string; node: { short_id: string } }[] }> {
    const { data } = await http.get(`/data/${shortId}/lineage`)
    return data
  },
  async repository(shortId: string): Promise<{ short_id: string; files: { name: string; size: number; mime: string; hash: string; download: { endpoint: string; file_key: string } }[]; count: number }> {
    const { data } = await http.get(`/data/${shortId}/repository`)
    return data
  },
  async similar(shortId: string): Promise<{ same_hash: { short_id: string; name: string }[]; same_name: { short_id: string; name: string }[]; series: unknown[]; cache_source: unknown[]; note?: string }> {
    const { data } = await http.get(`/data/${shortId}/similar`)
    return data
  },
  async createDownload(shortId: string, file_key: string): Promise<{ download_id: string; expires_in: number }> {
    const { data } = await http.post(`/data/${shortId}/downloads`, { file_key, kind: 'repository' })
    return data
  },
  async compare(shortIds: string[]): Promise<{ compatible: boolean; items: Record<string, unknown>[] }> {
    const { data } = await http.post('/data/compare', { short_ids: shortIds })
    return data
  },

  // ---- 导入/导出 ----
  async importFile(file: File, confirmed_type = 'SinglefileData'): Promise<Record<string, unknown>> {
    const form = new FormData()
    form.append('file', file)
    form.append('confirmed_type', confirmed_type)
    const { data } = await http.post('/imports', form)
    return data
  },
  async archiveImportPlan(file: File): Promise<Record<string, unknown>> {
    const form = new FormData()
    form.append('file', file)
    const { data } = await http.post('/imports/archive/plan', form)
    return data
  },
  async archiveImportExecute(file: File, merge_mode = 'none'): Promise<Record<string, unknown>> {
    const form = new FormData()
    form.append('file', file)
    form.append('merge_mode', merge_mode)
    const { data } = await http.post('/imports/archive/execute', form)
    return data
  },
  async remoteDataOp(shortId: string, action: 'check' | 'retrieve' | 'stash' | 'restore' | 'clean'): Promise<Record<string, unknown>> {
    const { data } = await http.post(`/remote-data/${shortId}/${action}`)
    return data
  },
  async archivePlan(data_short_ids: string[]): Promise<Record<string, unknown>> {
    const { data } = await http.post('/exports/archive/plan', { data_short_ids })
    return data
  },

  // ---- 资源 ----
  async computers(): Promise<{ items: Record<string, unknown>[] }> {
    const { data } = await http.get('/computers')
    return data
  },
  async compatibleCodes(templateId: string): Promise<{ items: Record<string, unknown>[]; count: number }> {
    const { data } = await http.get('/codes/compatible', { params: { template_id: templateId } })
    return data
  },
  async compatibleComputers(codeId?: string): Promise<{ items: Record<string, unknown>[]; count: number }> {
    const { data } = await http.get('/computers/compatible', { params: { code_id: codeId } })
    return data
  },
}
