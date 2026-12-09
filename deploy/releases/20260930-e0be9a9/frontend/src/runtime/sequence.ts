import {
  applyPhotoMeta,
  bundle,
  clip,
  every,
  fetchJson,
  listen,
  pad,
  sequenceUrl,
  setText,
  type Disposer,
  type PhotoRecord,
} from './shared'

const WEEK_EN = ['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT']
const WEEK_ZH = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']
const MONTHS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC']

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

async function paintWeather() {
  const tempEl = document.getElementById('weather-temp')
  const descEl = document.getElementById('weather-desc')
  const iconEl = document.getElementById('weather-icon')
  if (!tempEl && !descEl && !iconEl) return
  const closed = (isClosed: boolean) => {
    if (tempEl && descEl && iconEl) {
      tempEl.textContent = isClosed ? '' : ''
      iconEl.textContent = ''
      descEl.textContent = isClosed ? '天气已关闭' : '暂无数据'
      return
    }
    if (descEl) descEl.textContent = isClosed ? '天气已关闭' : ''
    if (tempEl) tempEl.textContent = isClosed ? '' : ''
  }
  try {
    const data = await fetchJson<{ enabled?: boolean; current?: { temperature_2m?: number; weather_code?: number } }>('/api/weather-config')
    if (!data.enabled || !data.current || !Number.isFinite(Number(data.current.temperature_2m))) {
      closed(true)
      return
    }
    const temp = Math.round(Number(data.current.temperature_2m))
    const code = Number(data.current.weather_code ?? 0)
    const icon = iconFromCode(code)
    const desc = descFromCode(code)
    if (tempEl && descEl && iconEl) {
      tempEl.textContent = temp + '°C'
      iconEl.textContent = icon
      descEl.textContent = desc
    } else if (descEl) {
      descEl.textContent = desc + ' • ' + temp + '°C'
    } else if (tempEl) {
      tempEl.textContent = temp + '°C ' + icon
    }
  } catch {
    closed(false)
  }
}

function paintClock(themeId: string) {
  const now = new Date()
  setText('clock-time', pad(now.getHours()) + ':' + pad(now.getMinutes()))
  if (themeId === 'style17') {
    setText('clock-date', now.getFullYear() + '.' + pad(now.getMonth() + 1) + '.' + pad(now.getDate()) + ' [' + WEEK_EN[now.getDay()] + ']')
    return
  }
  if (themeId === 'style21') {
    setText('clock-date', (now.getMonth() + 1) + '月' + now.getDate() + '日 · ' + WEEK_ZH[now.getDay()])
    return
  }
  if (themeId === 'style20') return
  setText('clock-date', now.getFullYear() + '年' + (now.getMonth() + 1) + '月' + now.getDate() + '日 ' + WEEK_ZH[now.getDay()])
}

function tapeDate(dateValue: string | null | undefined): string {
  const match = /(\d{4})\D+(\d{1,2})\D+(\d{1,2})/.exec(String(dateValue || ''))
  // 未知拍摄日期返回空，由调用方显示占位符，不回填今天
  if (!match) return ''
  return MONTHS[Number(match[2]) - 1] + ' ' + pad(Number(match[3])) + ' ' + match[1]
}

export function startSequence(themeId: string): Disposer {
  let photos: PhotoRecord[] = []
  let currentIndex = 0
  let failStreak = 0
  const main = document.getElementById('main-img') as HTMLImageElement | null

  const showPhoto = (index: number) => {
    if (!photos.length || !main) return
    currentIndex = (index + photos.length) % photos.length
    const photo = photos[currentIndex]
    applyPhotoMeta(photo)
    const url = sequenceUrl(photo)
    const reveal = () => {
      failStreak = 0
      main.classList.add('loaded')
      document.getElementById('photo-tile')?.classList.remove('photo-load-error')
    }
    main.onload = reveal
    main.onerror = () => {
      main.onerror = null
      failStreak += 1
      document.getElementById('photo-tile')?.classList.add('photo-load-error')
      if (failStreak < photos.length) showPhoto(currentIndex + 1)
    }
    main.classList.remove('loaded')
    main.src = url
    if (main.complete && main.naturalWidth > 0) reveal()
    const background = document.getElementById('bg-img') as HTMLImageElement | null
    if (background) background.src = url
    const label = document.getElementById('vinyl-label-img') as HTMLImageElement | null
    if (label) label.src = url
    if (themeId === 'style20') {
      setText('tape-date', 'PLAY ▸ ' + (tapeDate(photo.date) || '----'))
      const finder = document.getElementById('viewfinder')
      finder?.classList.add('jitter')
      document.querySelectorAll<HTMLElement>('.tracking').forEach((node) => {
        node.style.opacity = '1'
      })
      window.setTimeout(() => {
        finder?.classList.remove('jitter')
        document.querySelectorAll<HTMLElement>('.tracking').forEach((node) => {
          node.style.opacity = '0'
        })
      }, 280)
    }
    if (themeId === 'style21') {
      const match = /(\d{4})\D+(\d{1,2})\D+(\d{1,2})/.exec(String(photo.date || ''))
      const node = document.getElementById('photo-date')
      if (node) {
        node.textContent = match ? match[1] + '.' + pad(Number(match[2])) + '.' + pad(Number(match[3])) : ''
        node.style.display = match ? '' : 'none'
      }
    }
  }

  const nextImage = () => showPhoto(currentIndex + 1)
  const prevImage = () => showPhoto(currentIndex - 1)
  window.nextImage = nextImage
  window.prevImage = prevImage

  void fetchJson<PhotoRecord[]>('/api/photos').then((data) => {
    if (!Array.isArray(data) || data.length === 0) return
    photos = data
    setText('stat-count', String(photos.length))
    showPhoto(0)
  }).catch(() => undefined)
  const tile = document.getElementById('photo-tile')
  const onTile = () => nextImage()
  tile?.addEventListener('click', onTile)

  const loadMemo = async () => {
    const list = await fetchJson<Array<{ content?: string; sender?: string }>>('/api/messages?limit=10')
    const latest = list[list.length - 1]
    if (!latest?.content) return
    if (themeId === 'style20') setText('memo-line', latest.content ? 'MEMO ▸ ' + clip(latest.content, 42) : '')
    if (themeId === 'style21') {
      setText('memo-content', clip(latest.content, 60))
      setText('memo-sender', latest.sender ? '—— ' + clip(latest.sender, 12) : '')
    }
  }
  if (themeId === 'style20' || themeId === 'style21') {
    void loadMemo().catch(() => undefined)
  }
  void paintWeather()
  paintClock(themeId)
  let rec: Disposer | undefined
  if (themeId === 'style20') {
    const started = Date.now()
    setText('rec-counter', '00:00:00')
    rec = every(1000, () => {
      const seconds = Math.floor((Date.now() - started) / 1000)
      setText('rec-counter', pad(Math.floor(seconds / 3600)) + ':' + pad(Math.floor(seconds / 60) % 60) + ':' + pad(seconds % 60))
    })
  }
  const card = document.querySelector('.prism-photo-card') as HTMLElement | null
  const onPointer = (event: MouseEvent) => {
    if (!card) return
    const x = (window.innerWidth / 2 - event.clientX) / 40
    const y = (window.innerHeight / 2 - event.clientY) / 40
    card.style.transform = 'rotateY(' + (-x).toFixed(2) + 'deg) rotateX(' + y.toFixed(2) + 'deg)'
  }
  if (card) window.addEventListener('mousemove', onPointer)

  return bundle([
    every(1000, () => paintClock(themeId)),
    every(8000, nextImage),
    themeId === 'style20' ? rec : undefined,
    themeId === 'style20' || themeId === 'style21' ? every(60000, () => { void loadMemo().catch(() => undefined) }) : undefined,
    every(30 * 60 * 1000, () => { void paintWeather() }),
    card ? () => window.removeEventListener('mousemove', onPointer) : undefined,
    listen(document, 'visibilitychange', () => {
      if (document.hidden) return
      paintClock(themeId)
      if (themeId === 'style20' || themeId === 'style21') void loadMemo().catch(() => undefined)
    }),
    () => tile?.removeEventListener('click', onTile),
    () => {
      if (window.nextImage === nextImage) delete window.nextImage
      if (window.prevImage === prevImage) delete window.prevImage
    },
  ])
}
