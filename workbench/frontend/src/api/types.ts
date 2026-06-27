// 与后端 PRD §8 契约对齐的 TypeScript 类型

export interface User {
  id: number
  username: string
  display_name: string
  role: 'researcher' | 'lead' | 'data_admin' | 'resource_admin' | 'visitor'
}

export interface LoginResponse {
  user: User
  token: string
}

export interface ProjectSummary {
  short_id: string
  name: string
  goal: string
  owner_id: number
  members: number
}

export interface Template {
  id: string
  name: string
  process_type: string
  version: string
  scenario: string
  estimated_cost: string
  prerequisites: string
  source: string
}

export interface FormField {
  name: string
  label: string
  type: string
  widget: string
  required: boolean
  group: string
  fields?: { name: string; type: string; default: unknown; unit: string; help: string }[]
}

export interface FormSchema {
  template_id: string
  version: string
  fields: FormField[]
}

export interface PreflightResult {
  pass: boolean
  template_id: string
  estimated_runs: number
  matrix: Record<string, unknown>[]
  cost: string
  summary: string
  equivalent_runs?: { run_short_id: string | null; exit_status: number; judgement: string; quality: string; ctime: string }[]
  has_cache_hit?: boolean
}

export interface RunRef {
  short_id: string
  name: string
  pk: number
  exit_status: number | null
}

export interface BatchSubmitResult {
  batch_short_id: string
  template: string
  runs: RunRef[]
  count: number
}

export interface BatchSummary {
  batch_short_id: string
  status_counts: Record<string, number>
  judgement_board: Record<string, number>
}

export interface RunDetail {
  short_id: string
  name: string
  status: string
  exit_status: number | null
  is_failed: boolean
  timeline: { step: string; time: string; value?: string }[]
  inputs: { name: string; ref: NodeRef }[]
  outputs: { name: string; ref: NodeRef }[]
  diagnosis: { stage: string; reason: string; impact: string; action: string; exit_status: number } | null
  technical: Record<string, unknown>
}

export interface NodeRef {
  pk: number
  type: string
  short_id: string | null
}

export interface DataAsset {
  short_id: string
  name: string
  type: string
  node_type: string
  quality: string
  judgement: string
  creator: string | null
  created: string
  pk: number
}

export interface Paginated<T> {
  items: T[]
  next_cursor: string | null
  count: number
  total?: number
}

export interface ApiError {
  code: string
  message: string
}
