const API_BASE = import.meta.env.VITE_API_BASE || 'http://127.0.0.1:8000'

export type PlanItem = {
  id: number
  software_id: number
  software_name: string
  slug: string
  emoji: string
  version: string
  platform: string
  markdown: string
  script: string
  install_mode: string
  official_url: string
  updated_at: string
}

export type FeedbackItem = {
  id: number
  plan_id: number | null
  software_name: string
  version: string
  platform: string
  rating: string
  comment: string
  processed: boolean
  created_at: string
}

export type StatItem = {
  software_name: string
  version: string
  platform: string
  count: number
}

function authHeader(): Record<string, string> {
  const token = localStorage.getItem('zlm-admin-token') || ''
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (token) headers.Authorization = `Bearer ${token}`
  return headers
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...authHeader(),
      ...(init?.headers || {}),
    },
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const detail = (data as { detail?: string }).detail || `请求失败 ${res.status}`
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail))
  }
  return data as T
}

export function login(password: string) {
  return request<{ token: string }>('/api/admin/login', {
    method: 'POST',
    body: JSON.stringify({ password }),
  })
}

export function fetchPlans() {
  return request<{ items: PlanItem[] }>('/api/admin/plans')
}

export function updatePlan(id: number, markdown: string) {
  return request<PlanItem>(`/api/admin/plans/${id}`, {
    method: 'PUT',
    body: JSON.stringify({ markdown }),
  })
}

export function deletePlan(id: number) {
  return request<{ ok: boolean }>(`/api/admin/plans/${id}`, { method: 'DELETE' })
}

export function regeneratePlan(id: number) {
  return request<PlanItem>(`/api/admin/plans/${id}/regenerate`, { method: 'POST' })
}

export function fetchFeedback() {
  return request<{ items: FeedbackItem[] }>('/api/admin/feedback')
}

export function processFeedback(id: number, processed = true) {
  return request<{ ok: boolean }>(`/api/admin/feedback/${id}/process`, {
    method: 'POST',
    body: JSON.stringify({ processed }),
  })
}

export function fetchStats() {
  return request<{
    items: StatItem[]
    summary: { plans: number; feedback: number; software: number; selections: number }
  }>('/api/admin/stats')
}
