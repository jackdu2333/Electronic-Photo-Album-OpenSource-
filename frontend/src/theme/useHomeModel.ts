import { useEffect, useRef, useState } from 'react'
import { applyAmbient } from '../runtime/home'
import {
  csrfHeaders,
  fetchJson,
  pad,
  photoUrl,
  slideDurationMs,
  type ChatMessage,
  type PhotoRecord,
} from '../runtime/shared'
import { publishPhotoMeta } from './chrome'
import type { FrameProfile } from './chrome'
import { fetchPhotoCaptions, pickNextCaption } from './caption'

export interface HomeSlide {
  id: number
  url: string
  alt: string
  date: string
  age: string
  salvaged: boolean
  recommendChannel: string
  recommendReason: string
  portrait: boolean
  caption?: string
}

const WEEKS = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']

function babyAge(dateValue: string | null | undefined): string {
  const birthday = window.BABY_CONFIG?.birthday
  if (!dateValue || !birthday) return ''
  const birth = birthday.split('-').map((part) => Number(part))
  const photo = dateValue.split('-').map((part) => Number(part))
  if (birth.length < 3 || photo.length < 3 || birth.concat(photo).some((part) => Number.isNaN(part))) return ''
  let years = photo[0] - birth[0]
  let months = photo[1] - birth[1]
  if (photo[2] - birth[2] < 0) months -= 1
  if (months < 0) {
    years -= 1
    months += 12
  }
  if (years < 0) return ''
  const name = window.BABY_CONFIG?.name || '宝宝'
  if (years === 0 && months === 0) return name + ' 满月了'
  return name + (years > 0 ? ' ' + years + ' 岁' : '') + (months > 0 ? ' ' + months + ' 个月' : '') + '了'
}

function hello(hour: number): string {
  if (hour >= 5 && hour < 11) return '早上好'
  if (hour >= 11 && hour < 13) return '中午好'
  if (hour >= 13 && hour < 18) return '下午好'
  if (hour >= 18 && hour < 23) return '晚上好'
  return '夜深了'
}

export function useHomeModel(profile: FrameProfile) {
  const history = useRef<PhotoRecord[]>([])
  const current = useRef<PhotoRecord | null>(null)
  const preloaded = useRef<PhotoRecord | null>(null)
  const locked = useRef(false)
  const forced = useRef(false)
  const shownUrl = useRef('')
  const slideSeq = useRef(1)
  const shownCount = useRef(0)
  const [slides, setSlides] = useState<HomeSlide[]>([])
  const [caption, setCaption] = useState('')
  const captionAbortRef = useRef<AbortController | null>(null)
  const captionTimerRef = useRef<number | null>(null)
  const [status, setStatus] = useState<'loading' | 'ready' | 'empty' | 'error'>('loading')
  const [statusText, setStatusText] = useState('正在加载照片…')
  const [now, setNow] = useState(() => new Date())
  const [homeStyle, setHomeStyle] = useState(() => document.documentElement.getAttribute('data-home-style') || 'style-2')
  const [switcherOpen, setSwitcherOpen] = useState(false)
  const [adminOpen, setAdminOpen] = useState(false)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(false)
  const [toast, setToast] = useState('')
  const [weatherOn, setWeatherOn] = useState(true)
  // 天气未知/失败时不预置假占位，首帧即干净状态
  const [tempText, setTempText] = useState('')
  const [iconText, setIconText] = useState('')
  const [descText, setDescText] = useState('')

  const showToast = (message: string) => {
    setToast(message)
    window.setTimeout(() => setToast(''), 3200)
  }

  const pushSlide = (photo: PhotoRecord) => {
    publishPhotoMeta(photo)
    shownUrl.current = photo.url || ''
    const name = window.BABY_CONFIG?.name || '宝宝'
    const age = babyAge(photo.date)
    const hasCaptionsArray = Array.isArray(photo.ai_captions)
    const initialCaption = hasCaptionsArray
      ? pickNextCaption(photo.ai_captions, photo.id || photo.url)
      : ''
    const currentSeq = slideSeq.current
    const slide: HomeSlide = {
      id: currentSeq,
      url: photoUrl(photo),
      alt: typeof photo.tags === 'string' ? photo.tags : '照片',
      date: photo.date || '',
      age: age && String(photo.tags || '').includes(name) ? age : '',
      salvaged: photo.is_salvaged === true,
      recommendChannel: photo.recommend_channel ? String(photo.recommend_channel) : '',
      recommendReason: photo.recommend_reason ? String(photo.recommend_reason).trim() : '',
      portrait: false,
      caption: initialCaption,
    }
    setCaption(initialCaption)
    slideSeq.current += 1
    shownCount.current += 1
    setSlides((list) => [...list, slide].slice(-2))
    setStatus('ready')

    if (captionAbortRef.current) captionAbortRef.current.abort()
    if (captionTimerRef.current) window.clearTimeout(captionTimerRef.current)
    if (!initialCaption && !hasCaptionsArray && (photo.id || photo.url)) {
      const controller = new AbortController()
      captionAbortRef.current = controller
      captionTimerRef.current = window.setTimeout(() => {
        fetchPhotoCaptions(photo, controller.signal).then((caps) => {
          if (controller.signal.aborted) return
          const nextCaption = pickNextCaption(caps, photo.id || photo.url)
          setCaption(nextCaption)
          setSlides((list) => list.map((s) => s.id === currentSeq ? { ...s, caption: nextCaption } : s))
        }).catch(() => {
          if (!controller.signal.aborted) setCaption('')
        })
      }, 80)
    }

    window.setTimeout(() => {
      locked.current = false
    }, shownCount.current >= 2 ? 2500 : 0)
    window.setTimeout(() => {
      void fetchJson<PhotoRecord>('/api/get_photo').then((next) => {
        preloaded.current = next
      }).catch(() => undefined)
    }, 1500)
  }

  const nextPhoto = () => {
    const ready = preloaded.current
    preloaded.current = null
    const accept = (photo: PhotoRecord) => {
      if (current.current) history.current.push(current.current)
      if (history.current.length > 50) history.current.shift()
      current.current = photo
      pushSlide(photo)
    }
    if (ready?.url) {
      accept(ready)
      return
    }
    void fetchJson<PhotoRecord>('/api/get_photo').then(accept).catch((error: { status?: number }) => {
      locked.current = false
      if (error.status === 404) {
        setStatus('empty')
        setStatusText('相册里还没有照片')
      } else {
        setStatus('error')
        setStatusText('照片加载失败，请检查网络后重试。')
      }
    })
  }

  const prevPhoto = () => {
    const photo = history.current.pop()
    if (!photo) {
      nextPhoto()
      return
    }
    current.current = photo
    pushSlide(photo)
  }

  const navigate = (direction: 'next' | 'prev') => {
    if (locked.current) return
    locked.current = true
    if (direction === 'prev') prevPhoto()
    else nextPhoto()
  }
  const navigateRef = useRef(navigate)
  navigateRef.current = navigate

  const markPortrait = (id: number, portrait: boolean, image: HTMLImageElement) => {
    setSlides((list) => list.map((slide) => slide.id === id ? { ...slide, portrait } : slide))
    applyAmbient(image)
  }

  useEffect(() => {
    window.__FRAME_USER__ = profile.username
    window.BABY_CONFIG = { name: profile.babyName, birthday: profile.babyBirthday }
    const callNext = () => navigateRef.current('next')
    const callPrev = () => navigateRef.current('prev')
    window.nextImage = callNext
    window.prevImage = callPrev
    navigateRef.current('next')
    const clock = window.setInterval(() => setNow(new Date()), 1000)
    const advance = window.setInterval(() => {
      if (!forced.current) navigateRef.current('next')
    }, slideDurationMs())
    const watchForce = window.setInterval(() => {
      void fetchJson<{ force_url?: string }>('/api/status').then((data) => {
        if (data.force_url) {
          if (shownUrl.current !== data.force_url) {
            forced.current = true
            navigateRef.current('next')
          }
          return
        }
        if (forced.current) {
          forced.current = false
          navigateRef.current('next')
        }
      }).catch(() => undefined)
    }, 10000)
    // 键盘切图由 FrameApp 顶层统一监听分发（经 window.nextImage/prevImage 到达这里）
    const loadWeather = async () => {
      try {
        const data = await fetchJson<{ enabled?: boolean; current?: { temperature_2m?: number; weather_code?: number } }>('/api/weather-config')
        if (!data.enabled) {
          setWeatherOn(false)
          return
        }
        setWeatherOn(true)
        const code = Number(data.current?.weather_code ?? 0)
        const icons: Record<number, string> = { 0: '☀️', 1: '⛅', 2: '⛅', 3: '⛅' }
        const names: Record<number, string> = { 0: '晴', 1: '多云', 2: '多云', 3: '阴', 45: '雾', 48: '雾', 51: '小雨', 61: '小雨', 71: '小雪', 95: '雷雨' }
        setTempText(Math.round(Number(data.current?.temperature_2m)) + '°C')
        setIconText(icons[code] || (code >= 51 ? '🌧️' : '☁️'))
        setDescText(names[code] || '未知')
      } catch {
        setDescText('天气离线')
      }
    }
    void loadWeather()
    const weatherTimer = window.setInterval(() => { void loadWeather() }, 30 * 60 * 1000)
    return () => {
      window.clearInterval(clock)
      window.clearInterval(advance)
      window.clearInterval(watchForce)
      window.clearInterval(weatherTimer)
      if (window.nextImage === callNext) delete window.nextImage
      if (window.prevImage === callPrev) delete window.prevImage
    }
  }, [profile.babyBirthday, profile.babyName, profile.username])

  const loadMessages = () => {
    void fetchJson<ChatMessage[]>('/api/messages?limit=50').then(setMessages).catch(() => showToast('留言加载失败'))
  }

  useEffect(() => {
    loadMessages()
    const timer = window.setInterval(loadMessages, 30000)
    return () => window.clearInterval(timer)
  }, [profile.username])

  const send = () => {
    const content = draft.trim()
    if (!content || sending) return
    setSending(true)
    void fetch('/api/send', {
      method: 'POST',
      credentials: 'same-origin',
      headers: csrfHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ content }),
    }).then((response) => {
      if (!response.ok) throw new Error('send failed')
      setDraft('')
      loadMessages()
    }).catch(() => showToast('发送失败')).finally(() => setSending(false))
  }

  const chooseStyle = (style: string) => {
    if (style.startsWith('theme-')) {
      window.location.href = '/?theme=' + encodeURIComponent(style.replace('theme-', ''))
      return
    }
    const next = style === 'style-5' ? 'style-4' : style
    document.documentElement.setAttribute('data-home-style', next)
    localStorage.setItem('photoFrameHomeStyle', next)
    setHomeStyle(next)
    setSwitcherOpen(false)
  }

  const rawName = profile.username || '访客'
  const name = rawName.includes('@') ? rawName.split('@')[0] : rawName
  const day = now.getFullYear() + '年' + pad(now.getMonth() + 1) + '月' + pad(now.getDate()) + '日'
  const week = WEEKS[now.getDay()]
  const todayStr = now.getFullYear() + '-' + pad(now.getMonth() + 1) + '-' + pad(now.getDate())
  const rawBabyAge = profile.babyBirthday ? babyAge(todayStr) : ''
  let babyCurrentAge = ''
  if (rawBabyAge) {
    const cleanAge = rawBabyAge.replace(/了$/, '').trim()
    if (profile.babyName && cleanAge.startsWith(profile.babyName)) {
      const agePart = cleanAge.slice(profile.babyName.length).trim()
      babyCurrentAge = agePart ? profile.babyName + ' · ' + agePart : profile.babyName
    } else {
      babyCurrentAge = cleanAge
    }
  }

  return {
    slides,
    caption,
    status,
    statusText,
    greeting: hello(now.getHours()) + '，' + name,
    timeText: pad(now.getHours()) + ':' + pad(now.getMinutes()),
    day,
    week,
    babyCurrentAge,
    babyName: profile.babyName,
    babyBirthday: profile.babyBirthday,
    homeStyle,
    switcherOpen,
    setSwitcherOpen,
    adminOpen,
    setAdminOpen,
    messages,
    draft,
    setDraft,
    sending,
    toast,
    weatherOn,
    tempText,
    iconText,
    descText,
    username: profile.username,
    send,
    chooseStyle,
    retry: () => navigateRef.current('next'),
    prev: () => navigateRef.current('prev'),
    next: () => navigateRef.current('next'),
    markPortrait,
  }
}
