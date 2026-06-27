import axios from 'axios'

const http = axios.create({ baseURL: '/api/workbench/mvp' })

http.interceptors.request.use((c) => {
  const t = localStorage.getItem('workbench.token')
  if (t) c.headers.Authorization = `Bearer ${t}`
  return c
})

export interface ExperimentBrief {
  short_id: string
  name: string
  project_id: number
  task: string
  stage?: number | null
  node?: number | null
  is_standalone: boolean
  status: string
  judgement: string
  run_count: number
  created_at: string
}

export interface ExperimentDetail extends ExperimentBrief {
  template_id: string
  template_version?: string
  experiment_type?: string
  owner_id?: number
  parameter_snapshot?: Record<string, unknown> | null
  code_ref?: string | null
  computer_ref?: string | null
  queue?: string | null
  latest_run_short_id?: string | null
  output_data_ids?: string[]
  updated_at?: string
  runs?: { short_id: string }[]
}

export interface ExperimentCreateBody {
  name: string
  project_short_id: string
  template_id?: string
  is_standalone?: boolean
}

export interface ExperimentSubmitBody {
  data_inputs?: Record<string, string>
  parameters?: Record<string, unknown>
  code_short_id?: string | null
  computer_short_id?: string | null
  queue?: string | null
}

export interface BatchBrief {
  short_id: string
  name: string
  project_id: number
  template_id: string
  experiment_ids: string[]
  matrix?: unknown
  created_at: string
}

export const expApi = {
  list: async (params?: Record<string, string>): Promise<{ items: ExperimentBrief[]; count: number }> =>
    (await http.get('/experiments', { params })).data,
  create: async (body: ExperimentCreateBody): Promise<ExperimentDetail> =>
    (await http.post('/experiments', body)).data,
  detail: async (id: string): Promise<ExperimentDetail> =>
    (await http.get(`/experiments/${id}`)).data,
  submit: async (id: string, body: ExperimentSubmitBody): Promise<ExperimentDetail> =>
    (await http.post(`/experiments/${id}/submit`, body)).data,
  batches: async (project?: string): Promise<{ items: BatchBrief[]; count: number }> =>
    (await http.get('/experiment-batches', { params: project ? { project } : undefined })).data,
  compare: async (
    ids: string[],
  ): Promise<{
    experiment_ids: string[]
    compatible: boolean
    reason: string
    diffs: Array<Record<string, unknown>>
  }> => (await http.post('/experiments/compare', { experiment_ids: ids })).data,
}

// 项目列表（独立 axios，避免改动 client.ts）
const httpProj = axios.create({ baseURL: '/api/workbench' })
httpProj.interceptors.request.use((c) => {
  const t = localStorage.getItem('workbench.token')
  if (t) c.headers.Authorization = `Bearer ${t}`
  return c
})

export async function listProjects(): Promise<{ items: Array<{ short_id: string; name: string }> }> {
  return (await httpProj.get('/projects')).data
}

export function errMsg(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data as { detail?: string } | undefined
    return d?.detail || e.message
  }
  return (e as Error)?.message || '请求失败'
}
