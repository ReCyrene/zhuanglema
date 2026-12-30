const API_BASE = import.meta.env.VITE_API_BASE || 'http://127.0.0.1:8000'

export type Platform = 'windows' | 'macos' | 'linux'

export type Software = {
  id: number
  slug: string
  name: string
  aliases: string[]
  category: string
  official_url: string
  install_mode: string
  emoji: string
}

export type Plan = {
  id: number
  software_id: number
  version: string
  platform: string
  markdown: string
  script: string
  install_mode: string
  official_url: string
  software?: Software
  from_cache?: boolean
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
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

export function fetchPresets() {
  return request<{ items: Software[] }>('/api/software/presets')
}

export function resolveSoftware(query: string, platform: Platform) {
  return request<{
    software: Software
    versions: string[]
    default_version: string
    version_source: string
    cached: boolean
    platform: Platform
  }>('/api/software/resolve', {
    method: 'POST',
    body: JSON.stringify({ query, platform }),
  })
}

export function fetchVersions(softwareId: number, platform: Platform) {
  return request<{
    versions: string[]
    default_version: string
    version_source: string
  }>('/api/software/versions', {
    method: 'POST',
    body: JSON.stringify({ software_id: softwareId, platform }),
  })
}

export function generatePlan(softwareId: number, version: string, platform: Platform, force = false) {
  return request<Plan>('/api/plans/generate', {
    method: 'POST',
    body: JSON.stringify({ software_id: softwareId, version, platform, force }),
  })
}

export function sendFeedback(payload: {
  plan_id?: number
  software_name: string
  version: string
  platform: string
  rating: 'valid' | 'invalid'
  comment: string
}) {
  return request<{ ok: boolean; id: number }>('/api/feedback', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function detectBrowserPlatform(): Platform {
  const ua = navigator.userAgent.toLowerCase()
  if (ua.includes('mac')) return 'macos'
  if (ua.includes('linux')) return 'linux'
  return 'windows'
}
