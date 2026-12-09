import {
  applyPhotoMeta,
  bundle,
  clip,
  every,
  fetchJson,
  listen,
  pad,
  photoUrl,
  setText,
  type Disposer,
  type PhotoRecord,
} from './shared'

const WEEK = ['日', '一', '二', '三', '四', '五', '六']

function iconFromCode(code: number): string {
  if (code <= 3) return '☀️'
  if (code <= 48) return '🌫️'
  if (code <= 67) return '🌧️'
  if (code <= 77) return '❄️'
  if (code <= 86) return '🌨️'
  return '⛈️'
}

function paintClock(themeId: string) {
  const now = new Date()
  const hh = pad(now.getHours())
  const mm = pad(now.getMinutes())
  const ss = pad(now.getSeconds())
  const withSeconds = themeId === 'style9' || themeId === 'style10' || themeId === 'style11'
  setText('current-time', withSeconds ? hh + ':' + mm + ':' + ss : hh + ':' + mm)
  if (themeId === 'style10') {
    setText('current-date', now.getFullYear() + '/' + pad(now.getMonth() + 1) + '/' + pad(now.getDate()) + ' 星期' + WEEK[now.getDay()])
    return
  }
  if (themeId === 'style11') {
    setText('current-date', now.getFullYear() + '年' + (now.getMonth() + 1) + '月' + now.getDate() + '日 星期' + WEEK[now.getDay()])
    return
  }
  if (themeId === 'style9') {
    setText('current-date', now.getFullYear() + '年' + pad(now.getMonth() + 1) + '月' + pad(now.getDate()) + '日')
    return
  }
  setText('current-date', now.getFullYear() + '-' + pad(now.getMonth() + 1) + '-' + pad(now.getDate()))
}

function paintZenGreeting() {
  const hour = new Date().getHours()
  const greeting = hour >= 5 && hour < 11 ? '早安' : hour >= 11 && hour < 18 ? '午安' : '晚安'
  setText('zen-greeting', greeting)
}

async function paintWeather(themeId: string) {
  const temp = document.getElementById('weather-temp')
  if (!temp && !document.getElementById('weather-icon')) return
  try {
    const data = await fetchJson<{ enabled?: boolean; current?: { temperature_2m?: number; weather_code?: number } }>('/api/weather-config')
    const enabled = Boolean(data.enabled && data.current && Number.isFinite(Number(data.current.temperature_2m)))
    if (!enabled) {
      if (temp) temp.textContent = themeId === 'style7' || themeId === 'style8' ? '' : '天气关闭'
      setText('weather-location', '天气已关闭')
      return
    }
    const rounded = Math.round(Number(data.current?.temperature_2m))
    const code = Number(data.current?.weather_code ?? 0)
    if (temp) temp.textContent = rounded + '°C'
    setText('weather-icon', iconFromCode(code))
    setText('weather-location', '本地天气')
  } catch {
    if (temp && temp.textContent === '--°C') temp.textContent = ''
  }
}

async function paintQuote(themeId: string) {
  try {
    const data = await fetchJson<{ text?: string; source?: string; provider?: string }>('/api/daily-quote')
    if (!data.text) return
    if (themeId === 'style7') {
      const quote = document.getElementById('zen-quote')
      if (quote) {
        quote.textContent = clip(data.text, 36)
        quote.title = data.text
      }
      setText('quote-source-tag', '来源 ' + clip(data.source || data.provider || '每日一言', 10))
      return
    }
    setText('daily-quote-text', clip(data.text, 42))
    setText('daily-quote-source', clip(data.source || data.provider || '每日一言', 12))
  } catch {
    /* 一言失败不影响照片 */
  }
}

async function paintLatestMessage() {
  try {
    const list = await fetchJson<Array<{ content?: string }>>('/api/messages?limit=10')
    const latest = list[list.length - 1]
    const content = clip(latest?.content, 10)
    if (content) setText('latest-message-tag', '留言 ' + content)
  } catch {
    /* 留言缺失不影响主图 */
  }
}

function bindImage(image: HTMLImageElement, url: string, alt: string) {
  image.onerror = null
  image.alt = alt
  image.src = url
  image.onerror = () => {
    window.setTimeout(() => {
      void window.fetchMainPhoto?.()
    }, 1200)
  }
}

async function fetchMainPhoto() {
  const photo = await fetchJson<PhotoRecord>('/api/get_photo')
  if (!photo.url) return
  const url = photoUrl(photo)
  const alt = photo.url || '照片'
  const main = document.getElementById('main-photo') as HTMLImageElement | null
  const background = document.getElementById('main-photo-bg') as HTMLImageElement | null
  const display = document.getElementById('photo-display') as HTMLElement | null
  const frame = document.querySelector('.photo-frame') as HTMLElement | null
  const frameImage = frame?.querySelector('img') as HTMLImageElement | null
  if (main) bindImage(main, url, alt)
  if (background) background.src = url
  if (display) {
    const next = 'url("' + url + '")'
    if (display.style.backgroundImage !== next) display.classList.add('photo-switching')
    display.style.backgroundImage = next
    display.classList.add('loaded')
    window.setTimeout(() => display.classList.remove('photo-switching'), 420)
  }
  if (!main && frame && frameImage) {
    frame.style.setProperty('--photo-bg', 'url("' + url + '")')
    bindImage(frameImage, url, alt)
  }
  applyPhotoMeta(photo)
}

function initSakura() {
  const layer = document.getElementById('sakura-layer')
  if (!layer) return
  const count = window.innerWidth >= 2400 ? 7 : 5
  for (let index = 0; index < count; index += 1) {
    const petal = document.createElement('span')
    petal.className = 'petal'
    petal.style.left = (Math.random() * 100).toFixed(2) + '%'
    petal.style.opacity = '0.6'
    petal.style.animationDuration = (25 + Math.random() * 15).toFixed(1) + 's'
    petal.style.animationDelay = (-Math.random() * 20).toFixed(1) + 's'
    petal.style.setProperty('--drift-x', (Math.random() * 180 - 90).toFixed(0) + 'px')
    layer.appendChild(petal)
  }
}

function initFloatingFrame(): Disposer {
  const frame = document.querySelector('.photo-frame') as HTMLElement | null
  if (!frame) return () => {}
  frame.style.animationDelay = (Math.random() * 2).toFixed(2) + 's'
  const chip = document.createElement('div')
  chip.setAttribute('data-frame-node', '1')
  chip.style.cssText = 'position:fixed;right:24px;bottom:22px;z-index:30;padding:10px 16px;border-radius:999px;background:rgba(17,22,40,0.58);border:1px solid rgba(255,255,255,0.16);color:rgba(244,247,255,0.92);font-size:13px;letter-spacing:0.12em;font-variant-numeric:tabular-nums;'
  const tick = () => {
    const now = new Date()
    chip.textContent = pad(now.getHours()) + ':' + pad(now.getMinutes())
  }
  tick()
  document.body.appendChild(chip)
  let frameId = 0
  const onMove = (event: MouseEvent) => {
    if (frameId) return
    frameId = window.requestAnimationFrame(() => {
      const rect = frame.getBoundingClientRect()
      const rotateX = (event.clientY - rect.top - rect.height / 2) / 12
      const rotateY = (rect.width / 2 - (event.clientX - rect.left)) / 12
      frame.style.transform = 'translateY(-15px) scale(1.02) rotateX(' + rotateX.toFixed(2) + 'deg) rotateY(' + rotateY.toFixed(2) + 'deg)'
      frameId = 0
    })
  }
  const onLeave = () => {
    frame.style.transform = ''
  }
  frame.addEventListener('mousemove', onMove)
  frame.addEventListener('mouseleave', onLeave)
  const stopClock = every(1000, tick)
  return () => {
    frame.removeEventListener('mousemove', onMove)
    frame.removeEventListener('mouseleave', onLeave)
    chip.remove()
    stopClock()
  }
}

export function startRecommend(themeId: string): Disposer {
  window.fetchMainPhoto = () => fetchMainPhoto().catch(() => undefined)
  paintClock(themeId)
  if (themeId === 'style7') paintZenGreeting()
  if (themeId === 'style9') initSakura()
  const display = document.getElementById('photo-display')
  display?.classList.add('motion-active')
  void window.fetchMainPhoto()
  void paintWeather(themeId)
  if (themeId === 'style7' || themeId === 'style8') void paintQuote(themeId)
  if (themeId === 'style7') void paintLatestMessage()
  const floating = themeId === 'style12' ? initFloatingFrame() : undefined
  const onVisible = listen(document, 'visibilitychange', () => {
    if (document.hidden) return
    void window.fetchMainPhoto?.()
    void paintWeather(themeId)
  })
  return bundle([
    every(1000, () => paintClock(themeId)),
    every(5 * 60 * 1000, () => { void window.fetchMainPhoto?.() }),
    every(30 * 60 * 1000, () => { void paintWeather(themeId) }),
    themeId === 'style7' ? every(60 * 1000, paintZenGreeting) : undefined,
    themeId === 'style7' ? every(60 * 1000, () => { void paintLatestMessage() }) : undefined,
    themeId === 'style7' || themeId === 'style8' ? every(6 * 60 * 60 * 1000, () => { void paintQuote(themeId) }) : undefined,
    floating,
    onVisible,
    () => {
      delete window.fetchMainPhoto
    },
  ])
}
