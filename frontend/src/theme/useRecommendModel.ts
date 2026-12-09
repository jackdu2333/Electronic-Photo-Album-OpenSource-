import { useEffect, useRef, useState } from 'react'
import { publishPhotoMeta } from './chrome'
import {
  clip,
  fetchJson,
  pad,
  photoUrl,
  slideDurationMs,
  type PhotoRecord,
} from '../runtime/shared'
import { fetchPhotoCaptions, pickNextCaption } from './caption'

const WEEK = ['日', '一', '二', '三', '四', '五', '六']
const HISTORY_LIMIT = 50

export interface RecommendModel {
  now: Date
  photo: PhotoRecord | null
  caption: string
  url: string
  alt: string
  timeText: string
  dateText: string
  greeting: string
  tempText: string
  iconText: string
  locationText: string
  quoteText: string
  quoteSource: string
  messageText: string
  switching: boolean
  tilt: string
  setTilt: (value: string) => void
}

interface Snap {
  photo: PhotoRecord
  url: string
}

function iconFromCode(code: number): string {
  if (code <= 3) return '☀️'
  if (code <= 48) return '🌫️'
  if (code <= 67) return '🌧️'
  if (code <= 77) return '❄️'
  if (code <= 86) return '🌨️'
  return '⛈️'
}

function greetingFor(now: Date): string {
  const hour = now.getHours()
  if (hour >= 5 && hour < 11) return '早安'
  if (hour >= 11 && hour < 18) return '午安'
  return '晚安'
}

export function useRecommendModel(themeId: string): RecommendModel {
  const history = useRef<Snap[]>([])
  const current = useRef<Snap | null>(null)
  const [now, setNow] = useState(() => new Date())
  const [photo, setPhoto] = useState<PhotoRecord | null>(null)
  const [caption, setCaption] = useState('')
  const captionAbortRef = useRef<AbortController | null>(null)
  const captionTimerRef = useRef<number | null>(null)
  const [url, setUrl] = useState('')
  const [alt, setAlt] = useState('照片')
  // 天气未知/失败时不预置假占位，首帧即干净状态
  const [tempText, setTempText] = useState('')
  const [iconText, setIconText] = useState('')
  const [locationText, setLocationText] = useState('加载中...')
  const [quoteText, setQuoteText] = useState(themeId === 'style7' ? '风来听风，雨来听雨。' : '正在连接每日一言...')
  const [quoteSource, setQuoteSource] = useState(themeId === 'style7' ? '来源 每日一言' : '来源：系统')
  const [messageText, setMessageText] = useState('留言 暂无')
  const [switching, setSwitching] = useState(false)
  const [tilt, setTilt] = useState('')

  const applySnap = (snap: Snap) => {
    current.current = snap
    setPhoto(snap.photo)
    setUrl(snap.url)
    setAlt(snap.photo.url || '照片')
    publishPhotoMeta(snap.photo)

    if (captionAbortRef.current) captionAbortRef.current.abort()
    if (captionTimerRef.current) window.clearTimeout(captionTimerRef.current)

    if (Array.isArray(snap.photo.ai_captions)) {
      setCaption(pickNextCaption(snap.photo.ai_captions, snap.photo.id || snap.photo.url))
    } else if (snap.photo.id || snap.photo.url) {
      const controller = new AbortController()
      captionAbortRef.current = controller
      captionTimerRef.current = window.setTimeout(() => {
        fetchPhotoCaptions(snap.photo, controller.signal).then((caps) => {
          if (controller.signal.aborted) return
          setCaption(pickNextCaption(caps, snap.photo.id || snap.photo.url))
        }).catch(() => {
          if (!controller.signal.aborted) setCaption('')
        })
      }, 80)
    } else {
      setCaption('')
    }
  }

  const loadPhoto = async () => {
    const nextPhoto = await fetchJson<PhotoRecord>('/api/get_photo')
    if (!nextPhoto.url) return
    applySnap({ photo: nextPhoto, url: photoUrl(nextPhoto) })
  }
  const loadRef = useRef(loadPhoto)
  loadRef.current = loadPhoto

  useEffect(() => {
    const tick = window.setInterval(() => setNow(new Date()), 1000)
    return () => window.clearInterval(tick)
  }, [])

  useEffect(() => {
    if (!url) return
    setSwitching(true)
    const timer = window.setTimeout(() => setSwitching(false), 420)
    return () => window.clearTimeout(timer)
  }, [url])

  useEffect(() => {
    let alive = true
    const loadWeather = async () => {
      try {
        const data = await fetchJson<{ enabled?: boolean; current?: { temperature_2m?: number; weather_code?: number } }>('/api/weather-config')
        if (!alive) return
        const enabled = Boolean(data.enabled && data.current && Number.isFinite(Number(data.current.temperature_2m)))
        if (!enabled) {
          setTempText(themeId === 'style7' || themeId === 'style8' ? '' : '天气关闭')
          setLocationText('天气已关闭')
          return
        }
        setTempText(Math.round(Number(data.current?.temperature_2m)) + '°C')
        setIconText(iconFromCode(Number(data.current?.weather_code ?? 0)))
        setLocationText('本地天气')
      } catch {
        if (!alive) return
        setTempText('')
        setLocationText('暂无数据')
        setIconText('')
      }
    }
    const loadQuote = async () => {
      try {
        const data = await fetchJson<{ text?: string; source?: string; provider?: string }>('/api/daily-quote')
        if (!alive || !data.text) return
        if (themeId === 'style7') {
          setQuoteText(clip(data.text, 36))
          setQuoteSource('来源 ' + clip(data.source || data.provider || '每日一言', 10))
          return
        }
        setQuoteText(clip(data.text, 42))
        setQuoteSource(clip(data.source || data.provider || '每日一言', 12))
      } catch {
        /* 一言失败不影响照片 */
      }
    }
    const loadMessage = async () => {
      try {
        const list = await fetchJson<Array<{ content?: string }>>('/api/messages?limit=10')
        const content = clip(list[list.length - 1]?.content, 10)
        if (alive && content) setMessageText('留言 ' + content)
      } catch {
        /* 留言缺失不影响主图 */
      }
    }
    const nextImage = () => {
      const snap = current.current
      if (snap) {
        history.current.push(snap)
        if (history.current.length > HISTORY_LIMIT) history.current.shift()
      }
      void loadRef.current()
    }
    const prevImage = () => {
      const snap = history.current.pop()
      if (!snap || !alive) return
      applySnap(snap)
    }
    window.nextImage = nextImage
    window.prevImage = prevImage
    window.fetchMainPhoto = () => loadRef.current()
    void loadRef.current()
    void loadWeather()
    if (themeId === 'style7' || themeId === 'style8') void loadQuote()
    if (themeId === 'style7') void loadMessage()
    // 自动轮播与手动/遥控同路径，照片入历史栈，上一张可回退
    const photoTimer = window.setInterval(() => nextImage(), slideDurationMs())
    const weatherTimer = window.setInterval(() => { void loadWeather() }, 30 * 60 * 1000)
    const greetingTimer = themeId === 'style7' ? window.setInterval(() => setNow(new Date()), 60 * 1000) : 0
    const messageTimer = themeId === 'style7' ? window.setInterval(() => { void loadMessage() }, 60 * 1000) : 0
    const quoteTimer = themeId === 'style7' || themeId === 'style8'
      ? window.setInterval(() => { void loadQuote() }, 6 * 60 * 60 * 1000)
      : 0
    const onVisible = () => {
      if (document.hidden) return
      void loadRef.current()
      void loadWeather()
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      alive = false
      window.clearInterval(photoTimer)
      window.clearInterval(weatherTimer)
      if (greetingTimer) window.clearInterval(greetingTimer)
      if (messageTimer) window.clearInterval(messageTimer)
      if (quoteTimer) window.clearInterval(quoteTimer)
      document.removeEventListener('visibilitychange', onVisible)
      if (window.nextImage === nextImage) delete window.nextImage
      if (window.prevImage === prevImage) delete window.prevImage
      delete window.fetchMainPhoto
    }
  }, [themeId])

  const withSeconds = themeId === 'style9' || themeId === 'style10' || themeId === 'style11'
  const hh = pad(now.getHours())
  const mm = pad(now.getMinutes())
  const ss = pad(now.getSeconds())
  const timeText = withSeconds ? hh + ':' + mm + ':' + ss : hh + ':' + mm
  let dateText = now.getFullYear() + '-' + pad(now.getMonth() + 1) + '-' + pad(now.getDate())
  if (themeId === 'style10') {
    dateText = now.getFullYear() + '/' + pad(now.getMonth() + 1) + '/' + pad(now.getDate()) + ' 星期' + WEEK[now.getDay()]
  } else if (themeId === 'style11') {
    dateText = now.getFullYear() + '年' + (now.getMonth() + 1) + '月' + now.getDate() + '日 星期' + WEEK[now.getDay()]
  } else if (themeId === 'style9') {
    dateText = now.getFullYear() + '年' + pad(now.getMonth() + 1) + '月' + pad(now.getDate()) + '日'
  }

  return {
    now,
    photo,
    caption,
    url,
    alt,
    timeText,
    dateText,
    greeting: greetingFor(now),
    tempText,
    iconText,
    locationText,
    quoteText,
    quoteSource,
    messageText,
    switching,
    tilt,
    setTilt,
  }
}
