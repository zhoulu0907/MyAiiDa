import axios from 'axios'

// 独立模块：自建 axios 实例，不修改 src/api/client.ts。
const http = axios.create({ baseURL: '/api/workbench' })

http.interceptors.request.use((config) => {
  const token = localStorage.getItem('workbench.token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

export interface TaskSummary {
  short_id: string
  name: string
  project: number
  task_type: string
  current_stage: number | null
  status: string
  node_count: number
  completed_count: number
  failed_count: number
  owner: string | null
  created_at: string
}

export interface TaskNodeDetail {
  short_id: string
  name: string
  order: number
  node_type: string
  status: string
  bound_experiment_id: number | null
  predecessor_ids: number[]
  bound_run_short_id: string | null
  error_code: string | null
  error_message: string | null
}

export interface TaskStageDetail {
  short_id: string
  name: string
  order: number
  status: string
  node_count: number
  completed_count: number
  nodes: TaskNodeDetail[]
}

export interface TaskDetail {
  short_id: string
  name: string
  objective: string
  task_type: string
  template_id: string
  status: string
  current_stage_id: number | null
  node_count: number
  completed_count: number
  failed_count: number
  owner: string | null
  created_at: string
  stages: TaskStageDetail[]
}

export interface TaskCreateBody {
  name: string
  project_short_id: string
  objective?: string
  task_type?: string
  template_id?: string
}

export interface TaskCreateResult {
  short_id: string
  name: string
  status: string
  project: number
  template_id: string
  stages: Array<{ short_id: string; name: string; order: number; nodes: Array<{ short_id: string; name: string; node_type: string }> }>
  created_process_node: boolean
}

export interface ValidationResult {
  valid: boolean
  errors: string[]
}

export interface StartResult {
  short_id: string
  status: string
  completed_count: number
  failed_count: number
  root_process_uuid: string | null
  stages: Array<{ short_id: string; status: string; completed: number }>
}

export interface BindExperimentResult {
  node_short_id: string
  bound_experiment_id: number
  bound_experiment_short_id: string
}

export interface ReplayEvent {
  event: string
  short_id?: string
  name?: string
  node_type?: string
  from?: string
  to?: string
  status?: string
  order?: number
  ts?: string
}

export interface TaskResultEntry {
  node_short_id: string
  name: string
  status: string
  bound_experiment_id: number | null
  output_data_ids?: string[]
  experiment_short_id?: string
  experiment_status?: string
  experiment_output_data_ids?: string[]
}

export interface TaskResults {
  short_id: string
  status: string
  result_data_ids: string[]
  node_results: TaskResultEntry[]
}

export interface GraphNodeData {
  id: string
  label: string
  type: string
  short_id?: string
  status?: string
}

export interface GraphEdgeData {
  source: string
  target: string
  label?: string
}

export interface TaskGraphData {
  task_short_id: string
  nodes: GraphNodeData[]
  edges: GraphEdgeData[]
}

export const taskApi = {
  list: async (): Promise<{ items: TaskSummary[]; count: number }> =>
    (await http.get('/research-tasks')).data,
  create: async (body: TaskCreateBody): Promise<TaskCreateResult> =>
    (await http.post('/research-tasks', body)).data,
  detail: async (id: string): Promise<TaskDetail> =>
    (await http.get(`/research-tasks/${id}`)).data,
  validate: async (id: string): Promise<ValidationResult> =>
    (await http.post(`/research-tasks/${id}/validate`)).data,
  start: async (id: string): Promise<StartResult> =>
    (await http.post(`/research-tasks/${id}/start`)).data,
  bindExperiment: async (taskId: string, nodeId: string, expId: string): Promise<BindExperimentResult> =>
    (await http.post(`/research-tasks/${taskId}/nodes/${nodeId}/bind-experiment`, { experiment_short_id: expId })).data,
  replay: async (id: string): Promise<{ short_id: string; events: ReplayEvent[] }> =>
    (await http.get(`/research-tasks/${id}/replay`)).data,
  results: async (id: string): Promise<TaskResults> =>
    (await http.get(`/research-tasks/${id}/results`)).data,
  graphData: async (id: string): Promise<TaskGraphData> =>
    (await http.get(`/research-tasks/${id}/graph-data`)).data,
  // ---- 任务流程编排（task_designer）----
  addStage: async (tsk: string, body: { name: string; order?: number }): Promise<{ short_id: string; name: string; order: number }> =>
    (await http.post(`/research-tasks/${tsk}/stages`, body)).data,
  updateStage: async (tsk: string, stg: string, body: { name?: string; order?: number }): Promise<{ short_id: string; name: string; order: number }> =>
    (await http.put(`/research-tasks/${tsk}/stages/${stg}`, body)).data,
  deleteStage: async (tsk: string, stg: string): Promise<{ deleted: string }> =>
    (await http.delete(`/research-tasks/${tsk}/stages/${stg}`)).data,
  addNode: async (tsk: string, body: { stage_short_id: string; name: string; node_type: string; order?: number; predecessor_ids?: string[] }): Promise<{ short_id: string; name: string; node_type: string }> =>
    (await http.post(`/research-tasks/${tsk}/nodes`, body)).data,
  updateNode: async (tsk: string, nod: string, body: { name?: string; node_type?: string; order?: number; predecessor_ids?: string[] }): Promise<{ short_id: string; name: string; node_type: string }> =>
    (await http.put(`/research-tasks/${tsk}/nodes/${nod}`, body)).data,
  deleteNode: async (tsk: string, nod: string): Promise<{ deleted: string }> =>
    (await http.delete(`/research-tasks/${tsk}/nodes/${nod}`)).data,
  updateNodePosition: async (tsk: string, nod: string, x: number, y: number): Promise<{ short_id: string; position: { x: number; y: number } }> =>
    (await http.put(`/research-tasks/${tsk}/nodes/${nod}/position`, { x, y })).data,
  addEdge: async (tsk: string, src: string, tgt: string): Promise<{ source: string; target: string; created: boolean }> =>
    (await http.post(`/research-tasks/${tsk}/edges`, { source_nod_short_id: src, target_nod_short_id: tgt })).data,
  deleteEdge: async (tsk: string, src: string, tgt: string): Promise<{ source: string; target: string; deleted: boolean }> =>
    (await http.delete(`/research-tasks/${tsk}/edges`, { data: { source_nod_short_id: src, target_nod_short_id: tgt } })).data,
}
