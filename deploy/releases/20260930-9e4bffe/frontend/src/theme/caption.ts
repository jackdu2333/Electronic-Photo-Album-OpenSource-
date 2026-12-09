import type { PhotoRecord } from '../runtime/shared'

const lastCaptionIndexMap = new Map<string, number>()
const captionCache = new Map<string, string[]>()

export function parsePhotoId(photo: PhotoRecord | null | undefined): string {
  if (!photo) return ''
  if (photo.id) return String(photo.id)
  const target = photo.display_url || photo.url || ''
  const apiMatch = /\/api\/photos\/([^/?#]+)(?:\/(?:image|thumb))?/.exec(target)
  if (apiMatch && apiMatch[1]) {
    try {
      return decodeURIComponent(apiMatch[1])
    } catch {
      return apiMatch[1]
    }
  }
  return ''
}

export function pickNextCaption(captions: string[] | null | undefined, key?: string): string {
  if (!captions || !Array.isArray(captions) || captions.length === 0) return ''
  const list = captions.map((s) => String(s || '').trim()).filter(Boolean)
  if (list.length === 0) return ''
  if (list.length === 1) return list[0]

  const cacheKey = key ? String(key) : ''
  const previous = cacheKey ? lastCaptionIndexMap.get(cacheKey) : undefined
  const candidates = list.map((_, i) => i).filter((i) => i !== previous)
  const chosen = candidates.length > 0
    ? candidates[Math.floor(Math.random() * candidates.length)]
    : 0

  if (cacheKey) lastCaptionIndexMap.set(cacheKey, chosen)
  return list[chosen]
}

export async function fetchPhotoCaptions(
  photo: PhotoRecord | null | undefined,
  signal?: AbortSignal
): Promise<string[]> {
  if (!photo) return []
  const photoId = parsePhotoId(photo)
  if (Array.isArray(photo.ai_captions)) {
    if (photoId) captionCache.set(photoId, photo.ai_captions)
    return photo.ai_captions
  }
  if (!photoId) return []

  if (captionCache.has(photoId)) {
    return captionCache.get(photoId)!
  }

  try {
    const resp = await fetch('/api/photos/' + encodeURIComponent(photoId) + '/captions', {
      credentials: 'same-origin',
      signal,
    })
    if (!resp.ok) return []
    const data = (await resp.json()) as { captions?: string[] }
    const result = Array.isArray(data.captions) ? data.captions : []
    captionCache.set(photoId, result)
    return result
  } catch {
    return []
  }
}
