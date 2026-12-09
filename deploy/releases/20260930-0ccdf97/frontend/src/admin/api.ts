// 管理端统一请求助手。CSRF 从服务端渲染的 meta 标签读取，所有写请求带 X-CSRFToken。
export const csrfToken = document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || ''

export async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  if (init.method && init.method !== 'GET') headers.set('X-CSRFToken', csrfToken)
  const response = await fetch(path, { credentials: 'same-origin', ...init, headers })
  const data = (await response.json().catch(() => null)) as (T & { error?: string }) | null
  if (!response.ok) throw new Error(data?.error || `请求失败（${response.status}）`)
  return data as T
}

export function getJson<T>(path: string): Promise<T> {
  return requestJson<T>(path)
}

export function sendJson<T>(path: string, body?: unknown, method: 'POST' | 'DELETE' = 'POST'): Promise<T> {
  return requestJson<T>(path, { method, body: body === undefined ? undefined : JSON.stringify(body) })
}
