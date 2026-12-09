import { useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { fetchJson, type PhotoRecord } from '../runtime/shared'
import { fetchPhotoCaptions, pickNextCaption } from './caption'

export type CurationMode = 'waterfall' | 'panorama' | 'polaroid' | 'gallery' | 'editorial' | 'gallery_wall' | 'memory_board'

export interface TagStat {
  key: string
  label: string
  count: number
}

interface GalleryPage {
  items: PhotoRecord[]
  total: number
  tags?: TagStat[]
}

export function useCurationModel(mode: CurationMode) {
  const [items, setItems] = useState<PhotoRecord[]>([])
  const [caption, setCaption] = useState('')
  const [captionsMap, setCaptionsMap] = useState<Record<string, string>>({})
  const captionAbortRef = useRef<AbortController | null>(null)
  const captionTimerRef = useRef<number | null>(null)
  const [total, setTotal] = useState(0)
  const [tags, setTags] = useState<TagStat[]>([])
  const [filter, setFilterState] = useState('all')
  const [focus, setFocus] = useState(-1)
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)
  const offsetRef = useRef(0)
  const totalRef = useRef(0)
  const filterRef = useRef('all')
  const loadingRef = useRef(false)
  const itemsRef = useRef<PhotoRecord[]>([])
  const focusRef = useRef(-1)
  const abortRef = useRef<AbortController | null>(null)
  itemsRef.current = items
  focusRef.current = focus

  const load = async (reset: boolean) => {
    if (reset) {
      // 重置型加载（初次/切筛选）先作废在飞旧请求，防止旧筛选的数据和游标在新筛选下写回
      abortRef.current?.abort()
      loadingRef.current = false
    } else {
      if (loadingRef.current) return
      if (totalRef.current > 0 && offsetRef.current >= totalRef.current) return
    }
    const controller = new AbortController()
    abortRef.current = controller
    loadingRef.current = true
    setLoading(true)
    const offset = reset ? 0 : offsetRef.current
    if (reset) {
      offsetRef.current = 0
      setFailed(false)
    }
    try {
      const pageLimit = (mode === 'editorial' || mode === 'gallery_wall' || mode === 'memory_board') ? 48 : 24
      const query = mode === 'waterfall'
        ? '/api/gallery?limit=24&offset=' + offset + '&tag=' + encodeURIComponent(filterRef.current) + (offset === 0 ? '&stats=1' : '')
        : '/api/gallery?limit=' + pageLimit + '&offset=' + offset
      const page = await fetchJson<GalleryPage>(query, { signal: controller.signal })
      totalRef.current = page.total
      setTotal(page.total)
      if (mode === 'waterfall' && offset === 0 && page.tags) setTags(page.tags)
      offsetRef.current = offset + page.items.length
      setItems((current) => reset ? page.items : [...current, ...page.items])
    } catch {
      // 被切筛选作废的请求不算加载失败
      if (reset && !controller.signal.aborted) setFailed(true)
    } finally {
      // 代际校验：被作废的旧请求不得清理已接手的新请求状态
      if (abortRef.current === controller) {
        abortRef.current = null
        loadingRef.current = false
        setLoading(false)
      }
    }
  }
  const loadRef = useRef(load)
  loadRef.current = load

  useEffect(() => {
    void loadRef.current(true)
    const next = () => {
      if (mode === 'panorama') {
        const scroller = document.getElementById('scrollContainer')
        if (!scroller) return
        scroller.scrollBy({ left: Math.max(420, scroller.clientWidth * 0.8), behavior: 'smooth' })
        return
      }
      const count = itemsRef.current.length
      const current = focusRef.current
      const upcoming = current < 0 ? 0 : current + 1
      if (count === 0 || upcoming >= count) {
        void loadRef.current(false)
        return
      }
      flushSync(() => setFocus(upcoming))
    }
    const prev = () => {
      if (mode === 'panorama') {
        const scroller = document.getElementById('scrollContainer')
        if (!scroller) return
        scroller.scrollBy({ left: -Math.max(420, scroller.clientWidth * 0.8), behavior: 'smooth' })
        return
      }
      if (focusRef.current <= 0) return
      flushSync(() => setFocus(focusRef.current - 1))
    }
    window.nextImage = next
    window.prevImage = prev
    return () => {
      if (window.nextImage === next) delete window.nextImage
      if (window.prevImage === prev) delete window.prevImage
    }
  }, [mode])

  const activePhoto = focus >= 0 && focus < items.length ? items[focus] : (items[0] || null)

  useEffect(() => {
    if (captionAbortRef.current) captionAbortRef.current.abort()
    if (captionTimerRef.current) window.clearTimeout(captionTimerRef.current)

    if (!activePhoto) {
      setCaption('')
      return
    }

    const key = activePhoto.id || activePhoto.url || ''
    if (captionsMap[key]) {
      setCaption(captionsMap[key])
      return
    }

    if (Array.isArray(activePhoto.ai_captions)) {
      const cap = pickNextCaption(activePhoto.ai_captions, key)
      setCaption(cap)
      setCaptionsMap((prev) => ({ ...prev, [key]: cap }))
      return
    }

    const controller = new AbortController()
    captionAbortRef.current = controller
    captionTimerRef.current = window.setTimeout(() => {
      fetchPhotoCaptions(activePhoto, controller.signal).then((caps) => {
        if (controller.signal.aborted) return
        const nextCaption = pickNextCaption(caps, key)
        setCaption(nextCaption)
        if (nextCaption && key) {
          setCaptionsMap((prev) => ({ ...prev, [key]: nextCaption }))
        }
      }).catch(() => {
        if (!controller.signal.aborted) setCaption('')
      })
    }, 80)

    return () => {
      controller.abort()
      if (captionTimerRef.current) window.clearTimeout(captionTimerRef.current)
    }
  }, [activePhoto?.id, activePhoto?.url, focus])

  return {
    items,
    caption,
    captionsMap,
    total,
    tags,
    filter,
    focus,
    loading,
    failed,
    done: total > 0 && offsetRef.current >= total && !loading,
    setFilter: (value: string) => {
      filterRef.current = value
      setFilterState(value)
      setFocus(-1)
      void loadRef.current(true)
    },
    loadMore: () => loadRef.current(false),
    setFocus: (value: number) => setFocus(value),
    replaceItem: (index: number, photo: PhotoRecord) => {
      setItems((current) => current.map((item, itemIndex) => itemIndex === index ? photo : item))
    },
  }
}
