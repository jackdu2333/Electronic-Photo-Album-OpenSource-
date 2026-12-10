import { useEffect, useRef, useState } from 'react'
import {
  clip,
  fetchJson,
  pad,
  sequenceUrl,
  type PhotoRecord,
} from '../runtime/shared'
import { publishPhotoMeta } from './chrome'
import { fetchPhotoCaptions, pickNextCaption } from './caption'

const WEEK_EN = ['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT']
const WEEK_ZH = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']
const MONTHS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC']

export interface SequenceModel {
  now: Date
  url: string
  caption: string
  loaded: boolean
  error: boolean
  count: number
  timeText: string
  dateText: string
  tapeText: string
  recText: string
  photoDate: string
  showPhotoDate: boolean
  jitter: boolean
  memoLine: string
  memoContent: string
  memoSender: string
  tempText: string
  iconText: string
  descText: string
  next: () => void
  prev: () => void
  markLoaded: () => void
  markError: () => void
}

function iconFromCode(code: number): string {
  if (code <= 1) return '☀️'
  if (code <= 3) return '⛅'
  if (code <= 48) return '🌫️'
  if (code <= 57) return '🌦️'
  if (code <= 67) return '🌧️'
  if (code <= 77) return '❄️'
  if (code <= 86) return '🌨️'
  return '⛈️'
}

function descFromCode(code: number): string {
  if (code <= 1) return '晴'
  if (code <= 3) return '多云'
  if (code <= 48) return '雾'
  if (code <= 57) return '毛毛雨'
  if (code <= 67) return '雨'
  if (code <= 77) return '雪'
  if (code <= 86) return '阵雨'
  return '雷雨'
}

function tapeDate(dateValue: string | null | undefined): string {
  const match = /(\d{4})\D+(\d{1,2})\D+(\d{1,2})/.exec(String(dateValue || ''))
  // 未知拍摄日期返回空，由调用方显示占位符，不回填今天
  if (!match) return ''
  return MONTHS[Number(match[2]) - 1] + ' ' + pad(Number(match[3])) + ' ' + match[1]
}

function photoStamp(dateValue: string | null | undefined): string {
  const match = /(\d{4})\D+(\d{1,2})\D+(\d{1,2})/.exec(String(dateValue || ''))
  if (!match) return ''
  return match[1] + '.' + pad(Number(match[2])) + '.' + pad(Number(match[3]))
}

export function useSequenceModel(themeId: string): SequenceModel {
  const photosRef = useRef<PhotoRecord[]>([])
  const indexRef = useRef(0)
  const failRef = useRef(0)
  const startedRef = useRef(Date.now())
  const [now, setNow] = useState(() => new Date())
  const [url, setUrl] = useState('')
  const [caption, setCaption] = useState('')
  const captionAbortRef = useRef<AbortController | null>(null)
  const captionTimerRef = useRef<number | null>(null)
  const [loaded, setLoaded] = useState(false)
  const [error, setError] = useState(false)
  const [count, setCount] = useState(0)
  const [photo, setPhoto] = useState<PhotoRecord | null>(null)
  const [jitter, setJitter] = useState(false)
  const [memoLine, setMemoLine] = useState('')
  const [memoContent, setMemoContent] = useState('')
  const [memoSender, setMemoSender] = useState('')
  // 天气未知/关闭时不预置假占位，首帧即干净状态
  const [tempText, setTempText] = useState('')
  const [iconText, setIconText] = useState('')
  const [descText, setDescText] = useState('天气已关闭')

  // 分页窗口：每页 48 张，播到剩 8 张时预取下一页；整册元数据不再一次进浏览器
  const hasMoreRef = useRef(true)
  const offsetRef = useRef(0)
  const fetchingRef = useRef(false)
  const exhaustedRef = useRef(false)

  const fetchPage = async () => {
    if (fetchingRef.current || exhaustedRef.current) return []
    fetchingRef.current = true
    try {
      const page = await fetchJson<{ items: PhotoRecord[]; total: number }>('/api/gallery?limit=48&offset=' + offsetRef.current)
      offsetRef.current += page.items.length
      // 记录整册总数；不足一页说明已是末页，之后环形播放已加载的部分
      setCount(page.total)
      if (page.items.length < 48) {
        exhaustedRef.current = true
        hasMoreRef.current = false
      }
      return page.items
    } finally {
      fetchingRef.current = false
    }
  }

  const appendPhotos = (items: PhotoRecord[]) => {
    if (!items.length) return
    photosRef.current = [...photosRef.current, ...items]
  }

  const show = (index: number) => {
    const photos = photosRef.current
    if (!photos.length) return
    const current = (index + photos.length) % photos.length
    indexRef.current = current
    const nextPhoto = photos[current]
    // 播到窗口剩 8 张时预取下一页；取不到更多时回到第一张循环
    if (current >= photos.length - 8 && hasMoreRef.current) {
      void fetchPage().then(appendPhotos).catch(() => undefined)
    }
    publishPhotoMeta(nextPhoto)
    setPhoto(nextPhoto)
    setLoaded(false)
    setError(false)
    setUrl(sequenceUrl(nextPhoto))
    if (themeId === 'style20') {
      setJitter(true)
      window.setTimeout(() => setJitter(false), 280)
    }

    if (captionAbortRef.current) captionAbortRef.current.abort()
    if (captionTimerRef.current) window.clearTimeout(captionTimerRef.current)

    if (Array.isArray(nextPhoto.ai_captions)) {
      setCaption(pickNextCaption(nextPhoto.ai_captions, nextPhoto.id || nextPhoto.url))
    } else if (nextPhoto.id || nextPhoto.url) {
      const controller = new AbortController()
      captionAbortRef.current = controller
      captionTimerRef.current = window.setTimeout(() => {
        fetchPhotoCaptions(nextPhoto, controller.signal).then((caps) => {
          if (controller.signal.aborted) return
          setCaption(pickNextCaption(caps, nextPhoto.id || nextPhoto.url))
        }).catch(() => {
          if (!controller.signal.aborted) setCaption('')
        })
      }, 80)
    } else {
      setCaption('')
    }
  }

  const next = () => show(indexRef.current + 1)
  const prev = () => show(indexRef.current - 1)
  const nextRef = useRef(next)
  const prevRef = useRef(prev)
  nextRef.current = next
  prevRef.current = prev

  useEffect(() => {
    const tick = window.setInterval(() => setNow(new Date()), 1000)
    return () => window.clearInterval(tick)
  }, [])

  useEffect(() => {
    const timer = window.setInterval(() => nextRef.current(), 8000)
    return () => window.clearInterval(timer)
  }, [])

  useEffect(() => {
    let alive = true
    void fetchPage().then((items) => {
      if (!alive || !items.length) return
      appendPhotos(items)
      show(0)
    }).catch(() => undefined)
    const loadMemo = async () => {
      const list = await fetchJson<Array<{ content?: string; sender?: string }>>('/api/messages?limit=10')
      const latest = list[list.length - 1]
      if (!alive || !latest?.content) return
      if (themeId === 'style20') setMemoLine('MEMO ▸ ' + clip(latest.content, 42))
      if (themeId === 'style21') {
        setMemoContent(clip(latest.content, 60))
        setMemoSender(latest.sender ? '—— ' + clip(latest.sender, 12) : '')
      }
    }
    const loadWeather = async () => {
      try {
        const data = await fetchJson<{ enabled?: boolean; current?: { temperature_2m?: number; weather_code?: number } }>('/api/weather-config')
        if (!alive) return
        if (!data.enabled || !data.current || !Number.isFinite(Number(data.current.temperature_2m))) {
          setTempText('')
          setIconText('')
          setDescText('天气已关闭')
          return
        }
        const temp = Math.round(Number(data.current.temperature_2m))
        const code = Number(data.current.weather_code ?? 0)
        setTempText(temp + '°C')
        setIconText(iconFromCode(code))
        setDescText(descFromCode(code))
      } catch {
        if (!alive) return
        setDescText('暂无数据')
      }
    }
    if (themeId === 'style20' || themeId === 'style21') {
      void loadMemo().catch(() => undefined)
    }
    void loadWeather()
    const memoTimer = window.setInterval(() => {
      if (themeId === 'style20' || themeId === 'style21') void loadMemo().catch(() => undefined)
    }, 60000)
    const weatherTimer = window.setInterval(() => { void loadWeather() }, 30 * 60 * 1000)
    const onVisible = () => {
      if (document.hidden) return
      setNow(new Date())
      if (themeId === 'style20' || themeId === 'style21') void loadMemo().catch(() => undefined)
    }
    document.addEventListener('visibilitychange', onVisible)
    const callNext = () => nextRef.current()
    const callPrev = () => prevRef.current()
    window.nextImage = callNext
    window.prevImage = callPrev
    return () => {
      alive = false
      window.clearInterval(memoTimer)
      window.clearInterval(weatherTimer)
      document.removeEventListener('visibilitychange', onVisible)
      if (window.nextImage === callNext) delete window.nextImage
      if (window.prevImage === callPrev) delete window.prevImage
    }
  }, [themeId])

  const timeText = pad(now.getHours()) + ':' + pad(now.getMinutes())
  let dateText = now.getFullYear() + '年' + (now.getMonth() + 1) + '月' + now.getDate() + '日 ' + WEEK_ZH[now.getDay()]
  if (themeId === 'style17') {
    dateText = now.getFullYear() + '.' + pad(now.getMonth() + 1) + '.' + pad(now.getDate()) + ' [' + WEEK_EN[now.getDay()] + ']'
  } else if (themeId === 'style21') {
    dateText = (now.getMonth() + 1) + '月' + now.getDate() + '日 · ' + WEEK_ZH[now.getDay()]
  }
  const stamp = photoStamp(photo?.date)
  const seconds = Math.floor((now.getTime() - startedRef.current) / 1000)
  const recText = pad(Math.floor(seconds / 3600)) + ':' + pad(Math.floor(seconds / 60) % 60) + ':' + pad(seconds % 60)

  return {
    now,
    url,
    caption,
    loaded,
    error,
    count,
    timeText,
    dateText,
    tapeText: 'PLAY ▸ ' + (photo ? (tapeDate(photo.date) || '----') : '----'),
    recText,
    photoDate: stamp,
    showPhotoDate: Boolean(stamp),
    jitter,
    memoLine,
    memoContent,
    memoSender,
    tempText,
    iconText,
    descText,
    next,
    prev,
    markLoaded: () => {
      failRef.current = 0
      setLoaded(true)
      setError(false)
    },
    markError: () => {
      failRef.current += 1
      setError(true)
      if (failRef.current < photosRef.current.length) nextRef.current()
    },
  }
}
