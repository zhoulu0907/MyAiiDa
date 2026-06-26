import axios from 'axios'

const api = axios.create({ baseURL: '/api/provenance' })

export interface GraphNode {
  id: string
  node_type?: string
  [k: string]: unknown
}
export interface GraphEdge {
  source_id?: string
  target_id?: string
  source?: string
  target?: string
  edge_type?: string
  [k: string]: unknown
}
export interface Graph {
  nodes: GraphNode[]
  edges: GraphEdge[]
}

export const ProvenanceAPI = {
  taskGraph: (taskId: string, params: Record<string, unknown> = {}) =>
    api.get<Graph>(`/tasks/${taskId}/graph`, { params }).then((r) => r.data),
  upstream: (id: string, depth = 5) =>
    api.get<Graph>(`/artifacts/${id}/upstream`, { params: { depth } }).then((r) => r.data),
  downstream: (id: string, depth = 5) =>
    api.get<Graph>(`/artifacts/${id}/downstream`, { params: { depth } }).then((r) => r.data),
  lineage: (sourceType: string, sourceId: string, direction = 'upstream', depth = 3) =>
    api
      .get<Graph>(`/lineage`, {
        params: { source_type: sourceType, source_id: sourceId, direction, depth },
      })
      .then((r) => r.data),
  artifact: (id: string) => api.get(`/artifacts/${id}`).then((r) => r.data),
  experiment: (id: string) => api.get(`/experiments/${id}`).then((r) => r.data),
  stateAffected: (id: string) =>
    api.get(`/state-windows/${id}/affected-targets`).then((r) => r.data),
  reproducibility: (body: Record<string, unknown>) =>
    api.post(`/reproducibility-packages`, body).then((r) => r.data),
  postEvent: (ev: Record<string, unknown>) => api.post(`/events`, ev).then((r) => r.data),
}
