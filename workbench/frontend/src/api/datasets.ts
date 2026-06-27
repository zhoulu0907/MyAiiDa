import axios from 'axios'
import type { Paginated, DataAsset } from './types'

// 独立模块：为避免与并行 agent 冲突，本模块自行创建 axios 实例，
// 不修改 src/api/client.ts。TOKEN_KEY 字符串直接内联。
const http = axios.create({ baseURL: '/api/workbench' })

http.interceptors.request.use((config) => {
  const token = localStorage.getItem('workbench.token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

export interface DatasetItem {
  short_id: string
  name: string
  purpose?: string
  quality_gate?: string
  members: number
  type?: string
}

export interface DatasetRelease {
  dataset_short_id: string
  version: string
  member_uuids: string[]
  member_hashes: Record<string, string>
  created_by: string
}

export interface DatasetCreatePayload {
  name: string
  purpose?: string
  quality_gate?: string
  member_short_ids: string[]
}

export const datasetsApi = {
  list: async (): Promise<{ items: DatasetItem[]; count: number }> =>
    (await http.get('/datasets')).data,
  create: async (payload: DatasetCreatePayload): Promise<DatasetItem> =>
    (await http.post('/datasets', payload)).data,
  release: async (short_id: string): Promise<DatasetRelease> =>
    (await http.post(`/datasets/${short_id}/releases`)).data,
  // 成员多选的数据来源：复用数据资产目录接口
  catalog: async (): Promise<Paginated<DataAsset>> =>
    (await http.get('/data/catalog', { params: { limit: 200 } })).data,
}
