export interface PhotoRecord {
  id?: string
  url?: string
  display_url?: string
  thumb_url?: string
  date?: string | null
  tags?: string | string[] | null
  note_title?: string | null
  note_body?: string | null
  is_salvaged?: boolean
  recommend_channel?: string | null
  recommend_reason?: string | null
  title?: string
  ai_captions?: string[]
}

export interface ChatMessage {
  id?: string | number
  sender?: string
  content?: string
  timestamp?: string | number | null
}

export type Disposer = () => void

export function photoUrl(photo: PhotoRecord | null | undefined): string {
  if (!photo) return ''
  if (photo.display_url) return photo.display_url
  if (photo.url) {
    return '/static/photos/' + String(photo.url).split('/').map((part) => encodeURIComponent(part)).join('/')
  }
  return ''
}

export function sequenceUrl(photo: PhotoRecord): string {
  if (photo.display_url) return photo.display_url
  if (photo.id) return '/api/photos/' + encodeURIComponent(photo.id) + '/image'
  return photoUrl(photo)
}

export async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { credentials: 'same-origin', ...init })
  if (!response.ok) {
    const error = new Error('request failed') as Error & { status?: number }
    error.status = response.status
    throw error
  }
  return response.json() as Promise<T>
}

export function csrfHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const token = document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || ''
  return token ? { ...extra, 'X-CSRFToken': token } : extra
}

export function pad(value: number): string {
  return String(value).padStart(2, '0')
}

// 幻灯片展示时长（毫秒）。由后端 SLIDE_DURATION_SECONDS 经 frame-root 的
// data-slide-duration-ms 下发；缺失或非法时回退 300 秒。主屏与推荐单图共用。
// 序列主题（style17-21）是 8 秒电影节奏，独立设计，不读此值。
export function slideDurationMs(): number {
  const raw = document.getElementById('frame-root')?.dataset.slideDurationMs
  const value = Number(raw)
  return Number.isFinite(value) && value >= 10000 ? value : 300000
}

export function clip(value: unknown, max: number): string {
  const text = String(value || '').trim()
  if (!text) return ''
  return text.length > max ? text.slice(0, max) + '…' : text
}

export function setText(id: string, value: string) {
  const node = document.getElementById(id)
  if (node) node.textContent = value
}

export function every(ms: number, tick: () => void): Disposer {
  const id = window.setInterval(tick, ms)
  return () => window.clearInterval(id)
}

export function listen<K extends keyof DocumentEventMap>(
  target: Document | HTMLElement | Window,
  type: K,
  handler: (event: DocumentEventMap[K]) => void,
  options?: AddEventListenerOptions,
): Disposer {
  const wrapped = handler as EventListener
  target.addEventListener(type, wrapped, options)
  return () => target.removeEventListener(type, wrapped, options)
}

export function bundle(stops: Array<Disposer | undefined>): Disposer {
  return () => {
    stops.forEach((stop) => stop?.())
  }
}

export function normalizeTags(raw: PhotoRecord['tags']): string[] {
  if (!raw) return []
  if (Array.isArray(raw)) return raw.map((tag) => String(tag).trim()).filter(Boolean)
  return String(raw).split(/[\s,，;；|、/]+/).map((tag) => tag.trim()).filter(Boolean)
}

export function applyPhotoMeta(photo: PhotoRecord) {
  window.__applyUnifiedPhotoMeta?.(photo)
}
