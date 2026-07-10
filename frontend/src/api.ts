// Typed client for the bag_check API.

export interface TopicStats {
  topic: string
  msgtype: string
  count: number
  start_time: number | null
  end_time: number | null
  total_bytes: number
  avg_msg_size: number
  max_msg_size: number
  frequency_hz: number | null
  period_mean_s: number | null
  period_median_s: number | null
  period_min_s: number | null
  period_max_s: number | null
  jitter_s: number | null
  bandwidth_bps: number | null
  max_gap_s: number | null
}

export interface FieldInfo {
  path: string
  kind: 'numeric' | 'array_length'
}

export interface TopicAnalysis {
  stats: TopicStats
  fields: FieldInfo[]
  deserialize_error: string | null
}

export interface Anomaly {
  topic: string
  kind: string
  severity: 'info' | 'warning' | 'error'
  start_time: number
  end_time: number | null
  description: string
  value: number | null
  expected: number | null
  field_path: string | null
}

export interface BagSummary {
  id: string
  name: string
  uploaded_at: string
  upload_bytes: number
  start_time: number | null
  end_time: number | null
  duration_s: number
  message_count: number
  total_bytes: number
  topic_count: number
  anomaly_count: number
}

export interface BagDetail {
  id: string
  name: string
  uploaded_at: string
  start_time: number | null
  end_time: number | null
  duration_s: number
  message_count: number
  total_bytes: number
  topics: Record<string, TopicAnalysis>
  anomalies: Anomaly[]
}

export interface TimeSeries {
  topic: string
  field: string
  total_samples: number
  t: number[]
  v: (number | null)[]
}

export interface MessagePage {
  topic: string
  offset: number
  has_more: boolean
  messages: { t: number; size: number; data: unknown }[]
}

export interface TestReport {
  id: string
  received_at: string
  name: string
  passed: boolean
  bag_id?: string
  bag_name?: string | null
  duration_s?: number | null
  message_count?: number | null
  checks?: { topic: string; check: string; ok: boolean; message: string }[]
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, init)
  if (!resp.ok) {
    let detail = resp.statusText
    try {
      detail = (await resp.json()).detail ?? detail
    } catch {
      /* keep statusText */
    }
    throw new Error(detail)
  }
  if (resp.status === 204) return undefined as T
  return resp.json()
}

export const api = {
  listBags: () => request<BagSummary[]>('/api/bags'),
  getBag: (id: string) => request<BagDetail>(`/api/bags/${id}`),
  deleteBag: (id: string) =>
    request<void>(`/api/bags/${id}`, { method: 'DELETE' }),
  uploadBag: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<BagSummary>('/api/bags', { method: 'POST', body: form })
  },
  timeseries: (
    id: string,
    topic: string,
    field: string,
    opts: { start?: number; end?: number; maxPoints?: number } = {},
  ) => {
    const params = new URLSearchParams({ topic, field })
    if (opts.start !== undefined) params.set('start', String(opts.start))
    if (opts.end !== undefined) params.set('end', String(opts.end))
    params.set('max_points', String(opts.maxPoints ?? 1500))
    return request<TimeSeries>(`/api/bags/${id}/timeseries?${params}`)
  },
  messages: (
    id: string,
    topic: string,
    opts: { start?: number; end?: number; offset?: number; limit?: number } = {},
  ) => {
    const params = new URLSearchParams({ topic })
    if (opts.start !== undefined) params.set('start', String(opts.start))
    if (opts.end !== undefined) params.set('end', String(opts.end))
    params.set('offset', String(opts.offset ?? 0))
    params.set('limit', String(opts.limit ?? 25))
    return request<MessagePage>(`/api/bags/${id}/messages?${params}`)
  },
  listReports: () => request<TestReport[]>('/api/test-reports'),
}
